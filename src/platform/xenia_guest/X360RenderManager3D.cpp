/*
 * The engine's 3D renderer for this console.
 *
 * RenderManager3D::Draw is an empty virtual in the engine: the platform owns
 * the traversal. This walks the same path the Dreamcast port walks. For each
 * camera the object manager holds, it reads the camera's render queue and
 * visits every drawable in order; for each drawable it takes the owning
 * entity's world transform, multiplies it by the camera's view and
 * projection, and hands the mesh and that matrix to the Xenos backend
 * (mesh.c).
 *
 * Shading is the cooked material's base colour under one directional light
 * plus ambient, both read from the scene every frame so a light switched off
 * while running takes effect. The lighting math runs in the vertex shader
 * from the normal carried in the vertex stream, rather than being baked into
 * vertex colours at upload, for the same reason.
 *
 * Opaque/unlit textured materials reuse the existing texture shaders and upload
 * path with scene depth state. More than one directional light and per-submesh
 * materials remain unsupported.
 */
#include "X360RenderManager3D.hpp"

#include "X360RenderManager2D.hpp"

#include "Entity.hpp"
#include "ICamera.hpp"
#include "IDrawable3D.hpp"
#include "IRenderQueue3D.hpp"
#include "IRenderVisitor3D.hpp"
#include "CameraClearSettings.hpp"
#include "CameraProjectionUtils.hpp"
#include "ModelAsset.hpp"
#include "ObjectManager.hpp"
#include "AmbientLightComponent.hpp"
#include "AssetSerializer.hpp"
#include "DirectionalLightComponent.hpp"
#include "LightDirectionUtility.hpp"
#include "IContentStreamSource.hpp"
#include "PlatformMaterialAsset.hpp"
#include "EngineBinaryHeader.hpp"
#include "EngineBinaryHeaderSerializer.hpp"
#include "ShaderMaterialAsset.hpp"
#include "ShaderMaterialAssetBinarySerializer.hpp"
#include "X360EngineMath.hpp"
#include "x360_material_shadow_envelope.h"
#include "x360_planar_shadow.h"
#include "x360_planar_plan.h"
#include "x360_planar_submit.h"
#include "ShadowMapMode.hpp"
#include "float2.hpp"
#include "float3.hpp"
#include "float4.hpp"
#include "float4x4.hpp"

extern "C" {
#include "../../engine/math.h"
void hel_log(const char *message);
void hel_log_u32(const char *label, unsigned int value);
}

namespace {

/* A cooked model carries no vertex colours, so every vertex is white and the
   visible colour comes from the material and the lighting. This used to be a
   colour derived from the normal, which made a wrong normal or winding
   obvious; the normal now reaches the GPU itself, so lighting shows the same
   faults without standing in for the material. */
const float kWhite[4] = {1.0f, 1.0f, 1.0f, 1.0f};

} // namespace

namespace helengine::x360 {

struct PlanarDrawRecord {
    X360RuntimeModel* model;
    const X360RuntimeMaterial* material;
    HelMat4 world,mvp;
    HelDrawParams lighting;
};
struct PlanarDrawList {
    unsigned count=0;
    bool overflow=false,hasReceiver=false;
    PlanarDrawRecord records[HEL_PLANAR_MAX_OBJECTS];
};

/// <summary>Collects the drawables a camera's queue visits and draws each one.</summary>
class DrawableVisitor final : public ::IRenderVisitor3D {
public:
    DrawableVisitor(const HelMat4 &viewProjection, uint16_t cameraLayerMask,
                    const HelDrawParams &lighting, X360RenderManager3D &owner,PlanarDrawList* planar=nullptr)
        : viewProjection_(viewProjection), cameraLayerMask_(cameraLayerMask),
          lighting_(lighting), owner_(owner),planar_(planar) {}

    void Visit(::IDrawable3D *drawable) override {
        if (drawable == nullptr) {
            skipped_++;
            return;
        }
        ::Entity *entity = drawable->get_Parent();
        if (entity == nullptr || !entity->get_IsHierarchyEnabled() ||
            (entity->get_LayerMask() & cameraLayerMask_) == 0) {
            skipped_++;
            return;
        }
        X360RuntimeModel *model =
            dynamic_cast<X360RuntimeModel *>(drawable->get_Model());
        if (model == nullptr || model->mesh() == 0) {
            skipped_++;
            return;
        }

        /* Column vectors in the backend, so view-projection comes first and
           the model transform last. */
        ::float4x4 world = entity->get_WorldTransformMatrix();
        HelMat4 modelMatrix = hel_matrix_from_engine(world);
        HelMat4 mvp = hel_mul(viewProjection_, modelMatrix);

        /* The scene's lighting, with this drawable's own material colour on
           top. A drawable with no material draws white, which is what an
           untextured, uncoloured surface is. */
        HelDrawParams params = lighting_;
        const X360RuntimeMaterial *material = firstMaterial(drawable);
        if (material != nullptr) {
            params.base_color[0] = (float)((material->baseColor >> 24) & 0xFFu) / 255.0f;
            params.base_color[1] = (float)((material->baseColor >> 16) & 0xFFu) / 255.0f;
            params.base_color[2] = (float)((material->baseColor >> 8) & 0xFFu) / 255.0f;
            params.base_color[3] = (float)(material->baseColor & 0xFFu) / 255.0f;
        }

        // Column-major storage of the backend transpose is the Engine row matrix.
        const int error = material && material->program.view.data
            ? hel_draw_mesh_program(model->mesh(), &material->program, mvp.m, material->pixelConstants)
            : material && material->textureHandle() != 0
                ? (material->lambertLit
                    ? hel_draw_textured_lit(model->mesh(), &mvp, &modelMatrix, &params, material->textureHandle())
                    : hel_draw_textured(model->mesh(), &mvp, &modelMatrix, &params, material->textureHandle()))
                : hel_draw_shaded(model->mesh(), &mvp, &modelMatrix, &params);
        if (error != HEL_OK) {
            owner_.recordDrawError(error);
            if (material && material->textureHandle() != 0)
                he_cpp_custom::Fail("Xbox360 opaque textured mesh submission failed");
            return;
        }
        if (planar_ && (!material || !material->program.view.data)) {
            HelPlanarPlane receiverPlane;unsigned receiverFirst=0,receiverCount=0;
            const bool receives=(!material||material->receivesShadows)&&
                (!material||!material->textureHandle()||material->lambertLit);
            if (receives && hel_planar_find_receiver(model->shadowVertices(),model->vertexCount(),model->shadowIndices(),
                model->indexCount(),&modelMatrix,&receiverPlane,&receiverFirst,&receiverCount))planar_->hasReceiver=true;
            if (planar_->count>=HEL_PLANAR_MAX_OBJECTS)planar_->overflow=true;
            else {
                auto& record=planar_->records[planar_->count++];
                record.model=model;record.material=material;record.world=modelMatrix;
                record.mvp=mvp;record.lighting=params;
            }
        }
        drawn_++;
    }

    uint32_t drawn() const { return drawn_; }
    uint32_t skipped() const { return skipped_; }

private:
    /// <summary>The drawable's first material, or null when it has none.</summary>
    static const X360RuntimeMaterial *firstMaterial(::IDrawable3D *drawable) {
        Array<::RuntimeMaterial *> *materials = drawable->get_Materials();
        if (materials == nullptr || materials->get_Length() == 0) {
            return nullptr;
        }
        /* Submesh materials are not drawn separately yet: the backend issues
           one draw for the whole mesh, so only the first material can apply.
           A mesh with several would need one draw per submesh. */
        return dynamic_cast<const X360RuntimeMaterial *>((*materials)[0]);
    }

    const HelMat4 &viewProjection_;
    uint16_t cameraLayerMask_;
    const HelDrawParams &lighting_;
    X360RenderManager3D &owner_;
    PlanarDrawList* planar_;
    uint32_t drawn_ = 0;
    uint32_t skipped_ = 0;
};

X360RuntimeModel::X360RuntimeModel(HelMesh mesh, uint32_t vertexCount,
                                   uint32_t indexCount, HelPlanarPoint* vertices, uint16_t* indices)
    : mesh_(mesh), vertexCount_(vertexCount), indexCount_(indexCount),
      shadowVertices_(vertices), shadowIndices_(indices) {}

X360RuntimeModel::~X360RuntimeModel() { Dispose(); }

void X360RuntimeModel::Dispose() {
    if (mesh_ != 0) {
        hel_mesh_release(mesh_);
        mesh_ = 0;
    }
    delete[] shadowVertices_; shadowVertices_=nullptr;
    delete[] shadowIndices_; shadowIndices_=nullptr;
    ::RuntimeModel::Dispose();
}

::RuntimeModel *X360RenderManager3D::BuildModelFromRaw(::ModelAsset *data) {
    if (data == nullptr || data->Positions == nullptr) {
        hel_log("HEL render3d: model rejected, no positions");
        return nullptr;
    }
    if (data->Indices16 == nullptr) {
        /* 32-bit indices would need a second index path in the backend; the
           engine's own cooked models use 16-bit indices. */
        hel_log("HEL render3d: model rejected, 16-bit indices required");
        return nullptr;
    }

    const int32_t vertexCount = data->Positions->get_Length();
    const int32_t indexCount = data->Indices16->get_Length();
    if (vertexCount <= 0 || indexCount <= 0) {
        hel_log("HEL render3d: model rejected, empty");
        return nullptr;
    }
    const bool hasNormals = data->Normals != nullptr &&
                            data->Normals->get_Length() == vertexCount;
    const bool hasTexCoords = data->TexCoords != nullptr &&
                              data->TexCoords->get_Length() == vertexCount;

    HelVertex *vertices = new HelVertex[vertexCount];
    for (int32_t index = 0; index < vertexCount; ++index) {
        const ::float3 &position = (*data->Positions)[index];
        vertices[index].x = static_cast<float>(position.X);
        vertices[index].y = static_cast<float>(position.Y);
        vertices[index].z = static_cast<float>(position.Z);
        /* A model without normals is drawn facing the viewer rather than
           refused, because its geometry is still correct; it just cannot be
           lit. The count is reported once below. */
        if (hasNormals) {
            const ::float3 &normal = (*data->Normals)[index];
            vertices[index].nx = static_cast<float>(normal.X);
            vertices[index].ny = static_cast<float>(normal.Y);
            vertices[index].nz = static_cast<float>(normal.Z);
        } else {
            vertices[index].nx = 0.0f;
            vertices[index].ny = 0.0f;
            vertices[index].nz = 1.0f;
        }
        /* Keep authored normalized coordinates for the legacy textured shader.
           A model without coordinates retains the established zero default. */
        if (hasTexCoords) {
            const ::float2 &uv = (*data->TexCoords)[index];
            vertices[index].u = static_cast<float>(uv.X);
            vertices[index].v = static_cast<float>(uv.Y);
        } else {
            vertices[index].u = 0.0f;
            vertices[index].v = 0.0f;
        }
        vertices[index].r = kWhite[0];
        vertices[index].g = kWhite[1];
        vertices[index].b = kWhite[2];
        vertices[index].a = kWhite[3];
    }

    uint16_t *indices = new uint16_t[indexCount];
    for (int32_t index = 0; index < indexCount; ++index) {
        indices[index] = (*data->Indices16)[index];
    }

    HelMesh mesh = 0;
    const int error = hel_mesh_create(vertices, (uint32_t)vertexCount, indices,
                                      (uint32_t)indexCount, &mesh);
    HelPlanarPoint* shadowVertices=nullptr;
    if (error==HEL_OK) {
        shadowVertices=new HelPlanarPoint[vertexCount];
        for (int32_t i=0;i<vertexCount;i++)
            shadowVertices[i]={vertices[i].x,vertices[i].y,vertices[i].z};
    }
    delete[] vertices;
    if (error != HEL_OK) {
        delete[] indices;
        hel_log_u32("HEL render3d: mesh upload failed with", (uint32_t)error);
        return nullptr;
    }

    models_++;
    if (!hasNormals) {
        hel_log("HEL render3d: model has no normals, it cannot be lit");
    }
    hel_log_u32("HEL render3d: model built, vertices", (uint32_t)vertexCount);
    hel_log_u32("HEL render3d: model built, indices", (uint32_t)indexCount);
    X360RuntimeModel *runtimeModel = new X360RuntimeModel(
        mesh, (uint32_t)vertexCount, (uint32_t)indexCount,shadowVertices,indices);
    runtimeModel->SetRawModelAsset(data);
    runtimeModel->SetBounds(data->BoundsMin, data->BoundsMax);
    return runtimeModel;
}

::RuntimeModel *X360RenderManager3D::BuildModelFromCooked(
    HeCppString cookedAssetPath, ::IContentStreamSource *contentStreamSource) {
    /* A cooked model is a serialized ModelAsset in the archive. Once read it is
       the same thing BuildModelFromRaw already uploads, so the two paths do not
       differ after this point. */
    if (!contentStreamSource) {
        hel_log("HEL render3d: cooked model requested with no content source");
        return nullptr;
    }
    ::Stream *stream = contentStreamSource->OpenRead(cookedAssetPath);
    if (!stream) {
        hel_log("HEL render3d: cooked model is not in the image");
        hel_log(cookedAssetPath.c_str());
        return nullptr;
    }
    ::Asset *deserialized = ::AssetSerializer::Deserialize(stream);
    stream->Dispose();
    delete stream;
    ::ModelAsset *asset = dynamic_cast<::ModelAsset *>(deserialized);
    if (!asset) {
        hel_log("HEL render3d: cooked model did not deserialize");
        hel_log(cookedAssetPath.c_str());
        delete deserialized;
        return nullptr;
    }
    ::RuntimeModel *model = BuildModelFromRaw(asset);
    // Successful upload transfers the raw asset to RuntimeModel. Failed upload
    // has no owner to release its arrays, so this cooked path retains that duty.
    if (model == nullptr) { asset->Dispose(); delete asset; }
    return model;
}

#if defined(HELENGINE_RUNTIME_MATERIAL_RESOLUTION_COOKED_PLATFORM_OWNED)
::RuntimeMaterial *
X360RenderManager3D::BuildMaterialFromCooked(::PlatformMaterialAsset *materialAsset) {
    if (materialAsset && !materialAsset->TextureRelativePath.empty())
        he_cpp_custom::Fail("Xbox360 textured materials require the cooked path and content source overload");
    return buildPlatformMaterial(materialAsset);
}

X360RuntimeMaterial *X360RenderManager3D::buildPlatformMaterial(::PlatformMaterialAsset *materialAsset) {
    X360RuntimeMaterial *material = new X360RuntimeMaterial();
    /* The shared enum has only Unlit and MetalRoughPbr. Native Lambert is a
       separate bounded flag and must not advertise a metallic-roughness BRDF. */
    material->set_LightingModel(::RuntimeMaterialLightingModel::Unlit);
    if (materialAsset) {
        material->lambertLit = materialAsset->Lit;
        material->baseColor = ((uint32_t)materialAsset->BaseColorR << 24) |
                              ((uint32_t)materialAsset->BaseColorG << 16) |
                              ((uint32_t)materialAsset->BaseColorB << 8) |
                              (uint32_t)materialAsset->BaseColorA;
    }
    if (materials_ == 0) {
        hel_log_u32("HEL render3d: first cooked material colour RGBA",
                    material->baseColor);
    }
    materials_++;
    return material;
}

::RuntimeMaterial *X360RenderManager3D::BuildMaterialFromCooked(
    HeCppString cookedAssetPath, ::IContentStreamSource *contentStreamSource) {
    if (!contentStreamSource) {
        hel_log("HEL render3d: cooked material requested with no content source");
        return BuildMaterialFromCooked((::PlatformMaterialAsset *)nullptr);
    }
    ::Stream *stream = contentStreamSource->OpenRead(cookedAssetPath);
    if (!stream) {
        hel_log("HEL render3d: cooked material is not in the image");
        hel_log(cookedAssetPath.c_str());
        return BuildMaterialFromCooked((::PlatformMaterialAsset *)nullptr);
    }
    // The outer owned format adds only validated shadow flags. The inner
    // HELE material still uses the official SDK reader and numeric policy.
    uint8_t envelopeHeader[12] = {};
    const size_t materialLength = stream->Length();
    if (materialLength < 12 || materialLength > 1048588u)
        he_cpp_custom::Fail("Xbox360 material length outside bounded contract");
    for (unsigned i=0;i<12;i++) {
        const int byte=stream->ReadByte();
        if (byte<0) he_cpp_custom::Fail("Xbox360 material envelope truncated");
        envelopeHeader[i]=static_cast<uint8_t>(byte);
    }
    uint8_t shadowFlags=3; uint32_t innerLength=0;
    const int wrapped=hel_x360_material_envelope(envelopeHeader,static_cast<uint32_t>(materialLength),&shadowFlags,&innerLength);
    if (wrapped<0) he_cpp_custom::Fail("Xbox360 X3PM material envelope invalid");
    stream->SetPosition(wrapped?12:0);
    auto *header = ::EngineBinaryHeaderSerializer::Read(stream);
    if (header->FormatId == ::ShaderMaterialAssetBinarySerializer::FormatId) {
        if (wrapped) he_cpp_custom::Fail("Xbox360 X3PM requires PlatformMaterialAsset, not a shader material");
        auto *asset = ::ShaderMaterialAssetBinarySerializer::Deserialize(stream, header);
        auto *material = X360RuntimeMaterial::FromShaderAsset(asset);
        material->castsShadows=false;
        material->receivesShadows=false;
        asset->Dispose();
        delete asset;
        stream->Dispose();
        delete stream;
        materials_++;
        return material;
    }
    delete header;
    stream->SetPosition(wrapped?12:0);
    /* The payload is whatever the cooker serialized. A different asset type
       here means the build staged the wrong file, which is worth saying rather
       than reading as a default-coloured material. */
    ::PlatformMaterialAsset *asset = dynamic_cast<::PlatformMaterialAsset *>(
        ::AssetSerializer::Deserialize(stream));
    if (!asset) {
        hel_log("HEL render3d: cooked material did not deserialize");
        hel_log(cookedAssetPath.c_str());
    }
    if (wrapped && (!asset || stream->Position()!=materialLength))
        he_cpp_custom::Fail("Xbox360 X3PM inner material type/length/trailing bytes invalid");
    auto *material = buildPlatformMaterial(asset);
    material->castsShadows=(shadowFlags&1u)!=0;
    material->receivesShadows=(shadowFlags&2u)!=0;
    const HeCppString texturePath = asset ? asset->TextureRelativePath : HeCppString();
    // PlatformMaterialAsset has a destructor, but no Dispose in the generated ABI.
    delete asset;
    stream->Dispose();
    delete stream;
    if (!texturePath.empty()) attachCookedTexture(material, texturePath, cookedAssetPath, contentStreamSource);
    return material;
}

void X360RenderManager3D::attachCookedTexture(X360RuntimeMaterial *material,
    const HeCppString &texturePath, const HeCppString &materialPath, ::IContentStreamSource *source) {
    ::Core *core = get_OwnerCore();
    ::RenderManager2D *render2d = core ? core->get_RenderManager2D() : nullptr;
    ::RuntimeTexture *texture = render2d ? render2d->BuildTextureFromCooked(texturePath, source) : nullptr;
    auto *uploaded = dynamic_cast<X360RuntimeTexture *>(texture);
    if (!uploaded || !material->AdoptDiffuseTexture(texture, uploaded->handle)) {
        if (texture) { texture->Dispose(); delete texture; }
        material->Dispose();
        delete material;
        hel_log("HEL render3d: cooked diffuse texture upload failed");
        hel_log(materialPath.c_str());
        hel_log(texturePath.c_str());
        he_cpp_custom::Fail("Xbox360 opaque material requires a valid uploaded diffuse texture");
    }
}
#endif

/* The background the scene asked for.

   A scene has several cameras and each carries its own clear settings, so the
   one that owns the background is the first to draw: the lowest draw order
   that actually clears colour. The overlay cameras above it leave the colour
   buffer alone, which is how they compose over it.

   Depth is not read from here. The backend clears depth every frame because
   its depth buffer is EDRAM that does not survive the resolve, so a camera
   asking not to clear depth could not be honoured anyway. */
bool X360RenderManager3D::resolveClearColor(float *rgba) {
    ::Core *core = get_OwnerCore();
    ::ObjectManager *objectManager =
        core != nullptr ? core->get_ObjectManager() : nullptr;
    List<::ICamera *> *cameras =
        objectManager != nullptr ? objectManager->get_Cameras() : nullptr;
    const int32_t cameraCount = cameras != nullptr ? cameras->get_Count() : 0;

    ::ICamera *chosen = nullptr;
    for (int32_t index = 0; index < cameraCount; ++index) {
        ::ICamera *camera = cameras->get_Item(index);
        if (camera == nullptr) {
            continue;
        }
        ::CameraClearSettings settings = camera->get_ClearSettings();
        if (!settings.get_ClearColorEnabled()) {
            continue;
        }
        if (chosen == nullptr ||
            camera->get_CameraDrawOrder() < chosen->get_CameraDrawOrder()) {
            chosen = camera;
        }
    }
    if (chosen == nullptr || rgba == nullptr) {
        return false;
    }
    ::CameraClearSettings settings = chosen->get_ClearSettings();
    const ::float4 colour = settings.get_ClearColor();
    if (!reportedClearColor_) {
        reportedClearColor_ = true;
        /* Reported as 8-bit channels so the log line can be compared with a
           pixel read straight from a capture. */
        hel_log_u32("HEL render3d: authored clear colour RGBA",
                    (static_cast<uint32_t>(static_cast<double>(colour.X * 255.0f + 0.5f)) << 24) |
                        (static_cast<uint32_t>(static_cast<double>(colour.Y * 255.0f + 0.5f)) << 16) |
                        (static_cast<uint32_t>(static_cast<double>(colour.Z * 255.0f + 0.5f)) << 8) |
                        static_cast<uint32_t>(static_cast<double>(colour.W * 255.0f + 0.5f)));
    }
    rgba[0] = static_cast<float>(colour.X);
    rgba[1] = static_cast<float>(colour.Y);
    rgba[2] = static_cast<float>(colour.Z);
    rgba[3] = static_cast<float>(colour.W);
    return true;
}

/* Resolves the scene's lights into the constants one draw shades with.
   Read fresh every frame, because a scene can switch a light off while
   running and the cube scene does exactly that.

   Only the first directional light is used: the shader has one light term.
   Ambient lights are summed, which is what adding more of them means. No
   light is invented when a scene has none; the result is then black, and the
   count in the log says why rather than a made-up value hiding it. */
HelDrawParams X360RenderManager3D::resolveLighting(::ObjectManager *objectManager) {
    HelDrawParams params = {};
    params.base_color[0] = 1.0f;
    params.base_color[1] = 1.0f;
    params.base_color[2] = 1.0f;
    params.base_color[3] = 1.0f;
    if (objectManager == nullptr) {
        return params;
    }

    List<::AmbientLightComponent *> *ambientLights =
        objectManager->get_AmbientLights();
    const int32_t ambientCount =
        ambientLights != nullptr ? ambientLights->get_Count() : 0;
    for (int32_t index = 0; index < ambientCount; ++index) {
        ::AmbientLightComponent *light = ambientLights->get_Item(index);
        if (light == nullptr) {
            continue;
        }
        const ::float4 colour = light->get_Color();
        const float intensity = light->get_Intensity();
        params.ambient[0] += static_cast<float>(colour.X * intensity);
        params.ambient[1] += static_cast<float>(colour.Y * intensity);
        params.ambient[2] += static_cast<float>(colour.Z * intensity);
    }

    List<::DirectionalLightComponent *> *directionalLights =
        objectManager->get_DirectionalLights();
    const int32_t directionalCount =
        directionalLights != nullptr ? directionalLights->get_Count() : 0;
    for (int32_t index = 0; index < directionalCount; ++index) {
        ::DirectionalLightComponent *light = directionalLights->get_Item(index);
        if (light == nullptr || light->get_Parent() == nullptr ||
            !light->get_Parent()->get_IsHierarchyEnabled() || !isfinite(light->get_Intensity()) || light->get_Intensity()<=0) {
            continue;
        }
        /* The engine derives a directional light's world direction from its
           entity's forward axis; use its own utility rather than repeating
           that convention here, where it could drift. The utility returns the
           direction the light travels, and shading wants the vector from the
           surface towards it, which is the opposite. */
        const ::float3 travel = ::LightDirectionUtility::GetLightDirection(light);
        params.light_direction[0] = static_cast<float>(-travel.X);
        params.light_direction[1] = static_cast<float>(-travel.Y);
        params.light_direction[2] = static_cast<float>(-travel.Z);
        const ::float4 colour = light->get_Color();
        const float intensity = light->get_Intensity();
        params.light_color[0] = static_cast<float>(colour.X * intensity);
        params.light_color[1] = static_cast<float>(colour.Y * intensity);
        params.light_color[2] = static_cast<float>(colour.Z * intensity);
        break;
    }

    if (!reportedFirstDraw_) {
        hel_log_u32("HEL render3d: ambient lights", (uint32_t)ambientCount);
        hel_log_u32("HEL render3d: directional lights",
                    (uint32_t)directionalCount);
    }
    return params;
}

/* Uses exactly the first active directional light selected by the Lambert
   pass. An explicit shadow-disabled key does not promote a second fill light. */
static ::DirectionalLightComponent* planarDirectional(::ObjectManager* objects) {
    if (!objects) return nullptr;
    auto* lights=objects->get_DirectionalLights();
    if (!lights) return nullptr;
    for (int32_t i=0;i<lights->get_Count();i++) {
        auto* light=lights->get_Item(i);
        if (!light || !light->get_Parent() || !light->get_Parent()->get_IsHierarchyEnabled() ||
            !isfinite(light->get_Intensity()) || light->get_Intensity()<=0) continue;
        if (!hel_planar_light_active(true,light->get_ShadowsEnabled(),
            light->get_ShadowMapMode()==::ShadowMapMode::Disabled,light->get_Intensity(),
            light->get_ShadowStrength(),light->get_ShadowDistance())) return nullptr;
        return light;
    }
    return nullptr;
}

static int drawPlanarShadows(const PlanarDrawList& list,::DirectionalLightComponent* light,
    ::Entity* cameraEntity,const HelMat4& viewProjection) {
    if (!light || !list.count) return HEL_OK;
    // Large nonplanar-only scenes need no planar pass and keep rendering.
    // A supported receiver with an incomplete caster list must fail explicitly.
    if (list.overflow)return list.hasReceiver?HEL_ERR_MESH_LIMIT:HEL_OK;
    const auto direction=::LightDirectionUtility::GetLightDirection(light);
    float travel[3]={static_cast<float>(direction.X),static_cast<float>(direction.Y),static_cast<float>(direction.Z)};
    const auto position=cameraEntity->get_Position();
    const auto forward=::float4::RotateVector(::float3(0.f,0.f,-1.f),cameraEntity->get_Orientation());
    float f[3]={static_cast<float>(forward.X),static_cast<float>(forward.Y),static_cast<float>(forward.Z)};
    float length=sqrtf(f[0]*f[0]+f[1]*f[1]+f[2]*f[2]);
    if (!isfinite(length)||length<1e-6f)return HEL_ERR_MESH_INVALID;
    for(unsigned i=0;i<3;i++)f[i]/=length;
    /* This console's bounded profile uses authored ShadowDistance as camera
       view-depth cutoff, not spherical per-pixel distance. */
    HelPlanarPlane farPlane={{-f[0],-f[1],-f[2]},
        f[0]*static_cast<float>(position.X)+f[1]*static_cast<float>(position.Y)+
        f[2]*static_cast<float>(position.Z)+light->get_ShadowDistance()};
    HelPlanarObject objects[HEL_PLANAR_MAX_OBJECTS]={};
    HelPlanarSubmitDraw draws[HEL_PLANAR_MAX_OBJECTS]={};
    for(unsigned i=0;i<list.count;i++){
        const auto& record=list.records[i];const auto* material=record.material;
        const bool casts=!material||material->castsShadows;
        const bool receives=(!material||material->receivesShadows)&&
            (!material||!material->textureHandle()||material->lambertLit);
        objects[i]={record.model->shadowVertices(),record.model->vertexCount(),record.model->shadowIndices(),
            record.model->indexCount(),record.world,casts,receives};
        draws[i]={record.model->mesh(),record.mvp,record.world,record.lighting,material?material->textureHandle():0};
    }
    HelPlanarPlan plan;
    if (hel_planar_build_plan(objects,list.count,travel,&farPlane,&plan))return HEL_ERR_MESH_LIMIT;
    float strength=light->get_ShadowStrength();if(strength>1.f)strength=1.f;
    const uint32_t available=hel_ring_available();
    const int error=hel_planar_submit(&plan,objects,draws,&viewProjection,&farPlane,strength);
    unsigned casters=0,triangles=0;bool seen[HEL_PLANAR_MAX_OBJECTS]={};
    for(unsigned r=0;r<plan.count;r++)for(unsigned c=0;c<list.count;c++){
        const auto kind=plan.receivers[r].kind[c];
        if(kind&&!seen[c]){seen[c]=true;casters++;}
        if(kind==1)triangles+=objects[c].index_count/3;
        if(kind==2)triangles+=plan.receivers[r].clipped[c]/3;
    }
    static unsigned lastReceivers=~0u,lastCasters=~0u,lastPasses=~0u;
    if (!error&&(lastReceivers!=plan.count||lastCasters!=casters||lastPasses!=plan.draws)){
        lastReceivers=plan.count;lastCasters=casters;lastPasses=plan.draws;
        hel_log_u32("HEL planar shadows: receivers",plan.count);
        hel_log_u32("HEL planar shadows: unique casters",casters);
        hel_log_u32("HEL planar shadows: projected triangles",triangles);
        hel_log_u32("HEL planar shadows: extra passes",plan.draws);
        hel_log_u32("HEL planar shadows: clipped vertices",plan.clipped_vertices);
        hel_log_u32("HEL planar shadows: arena requested bytes",plan.clipped_vertices?plan.clipped_vertices*50u+plan.draws*4u:0u);
        hel_log_u32("HEL planar shadows: ring budget words",plan.draws?plan.draws*256u+1024u:0u);
        hel_log_u32("HEL planar shadows: ring available words",available);
    }
    return error;
}

/* One camera's 3D content. Returns without drawing when the camera cannot
   describe a view, which is not an error: a camera that carries only an
   interface is exactly that. */
void X360RenderManager3D::drawCamera3D(::ICamera *camera,
                                       const HelDrawParams &lighting,
                                       float aspect) {
    ::Entity *cameraEntity = camera->get_Parent();
    if (cameraEntity == nullptr) {
        return;
    }

    /* The view matrix is the inverse of the camera's world transform. The
       generated matrix type exposes the inverse transpose rather than the
       inverse, so transposing that gives the inverse. */
    ::float4x4 worldFromCamera = cameraEntity->get_WorldTransformMatrix();
    ::float4x4 inverseTranspose;
    if (!::float4x4::TryInverseTranspose__ref0_out1(worldFromCamera,
                                                    inverseTranspose)) {
        hel_log("HEL render3d: camera transform is not invertible");
        return;
    }
    ::float4x4 view;
    ::float4x4::Transpose__ref0_out1(inverseTranspose, view);
    /* The field of view comes from the authored camera, so a scene frames the
       same way here as on any other platform. */
    ::float4x4 projection =
        ::CameraProjectionUtils::CreatePerspectiveProjection(camera, aspect);

    /* The backend composes with column vectors, so projection comes first;
       the conversion transposes each engine matrix. */
    HelMat4 viewProjection = hel_mul(hel_matrix_from_engine(projection),
                                     hel_matrix_from_engine(view));

    ::IRenderQueue3D *queue = camera->get_RenderQueue3D();
    if (queue == nullptr) {
        return;
    }
    auto* core=get_OwnerCore();
    auto* shadowLight=planarDirectional(core?core->get_ObjectManager():nullptr);
    PlanarDrawList shadowDraws;
    DrawableVisitor visitor(viewProjection, camera->get_LayerMask(), lighting,
                            *this,shadowLight?&shadowDraws:nullptr);
    queue->VisitOrdered(&visitor);
    if (shadowLight) {
        const int shadowError=drawPlanarShadows(shadowDraws,shadowLight,cameraEntity,viewProjection);
        if (shadowError) {recordDrawError(shadowError);he_cpp_custom::Fail("Xbox360 planar shadow frame rejected before presentation");}
    }
    lastDrawnCount_ += visitor.drawn();
    lastSkippedCount_ += visitor.skipped();
}

void X360RenderManager3D::Draw() {
    lastDrawnCount_ = 0;
    lastSkippedCount_ = 0;
    lastDrawError_ = HEL_OK;

    ::Core *core = get_OwnerCore();
    ::ObjectManager *objectManager =
        core != nullptr ? core->get_ObjectManager() : nullptr;
    List<::ICamera *> *cameras =
        objectManager != nullptr ? objectManager->get_Cameras() : nullptr;
    const int32_t cameraCount = cameras != nullptr ? cameras->get_Count() : 0;
    if (cameraCount == 0) {
        /* An empty scene draws nothing; that is not an error. */
        return;
    }

    const HelDrawParams lighting = resolveLighting(objectManager);

    const float width = (float)hel_video_width();
    const float height = (float)hel_video_height();
    const float aspect = height > 0.0f ? width / height : 1.0f;

    /* The engine's frame calls only reach the 3D manager, so the 2D pass is
       driven from here, per camera, right after that camera's 3D content. The
       Windows backend does the same. Without it an authored interface reaches
       the console and is never drawn. */
    X360RenderManager2D *render2d = dynamic_cast<X360RenderManager2D *>(
        core != nullptr ? core->get_RenderManager2D() : nullptr);
    if (render2d != nullptr) {
        render2d->beginFrame();
    }

    /* Draw order decides what covers what, and the camera list is not in that
       order, so each pass takes the lowest order not yet drawn. The counts are
       small enough that this costs nothing worth avoiding. */
    int32_t visited = 0;
    int32_t previousOrder = -1;
    while (visited < cameraCount) {
        int32_t nextOrder = -1;
        for (int32_t index = 0; index < cameraCount; ++index) {
            ::ICamera *candidate = cameras->get_Item(index);
            if (candidate == nullptr) {
                visited++;
                continue;
            }
            const int32_t order = (int32_t)candidate->get_CameraDrawOrder();
            if (order <= previousOrder) {
                continue;
            }
            if (nextOrder < 0 || order < nextOrder) {
                nextOrder = order;
            }
        }
        if (nextOrder < 0) {
            break;
        }
        previousOrder = nextOrder;
        for (int32_t index = 0; index < cameraCount; ++index) {
        ::ICamera *camera = cameras->get_Item(index);
        if (camera == nullptr) {
            continue;
        }
        if ((int32_t)camera->get_CameraDrawOrder() != nextOrder) {
            continue;
        }
        visited++;
        drawCamera3D(camera, lighting, aspect);
        /* Always, even when the 3D pass above returned early. A camera that
           carries only an interface has no 3D queue and no transform worth
           inverting, and skipping its 2D content because of that is exactly
           how an authored interface goes missing. */
        if (render2d != nullptr) {
            render2d->renderCamera(camera);
        }
        }
    }

    if (render2d != nullptr) {
        render2d->endFrame();
    }

    if (!reportedFirstDraw_) {
        reportedFirstDraw_ = true;
        hel_log_u32("HEL render3d: first draw, cameras", (uint32_t)cameraCount);
        hel_log_u32("HEL render3d: first draw, drawables drawn",
                    lastDrawnCount_);
        hel_log_u32("HEL render3d: first draw, drawables skipped",
                    lastSkippedCount_);
    }
}

int32_t X360RenderManager3D::get_LastDrawCallCount() {
    return (int32_t)lastDrawnCount_;
}

void X360RenderManager3D::recordDrawError(int error) {
    if (lastDrawError_ == HEL_OK) {
        lastDrawError_ = error;
        hel_log_u32("HEL render3d: backend draw failed with", (uint32_t)error);
    }
}

void X360RenderManager3D::ReleaseModel(::RuntimeModel *model) {
    // Core invokes the model's virtual Dispose before deleting it. The platform
    // override retires GPU storage; present releases it after its final use.
    ::RenderManager3D::ReleaseModel(model);
}

} // namespace helengine::x360
