#pragma once
#include "RuntimeMaterial.hpp"
#include "RuntimeTexture.hpp"
#include "xenia_guest.h"

class ShaderMaterialAsset;

namespace helengine::x360 {

/// <summary>Owns one optional diffuse upload for opaque/unlit materials; shared MeshMaterialV1 remains textureless.</summary>
class X360RuntimeMaterial final : public ::RuntimeMaterial {
public:
    /// <summary>Releases the material's unique texture even when deletion was not preceded by Dispose.</summary>
    ~X360RuntimeMaterial() override { Dispose(); }

    /// <summary>Retires the upload exactly once and releases the base material's non-idempotent containers once.</summary>
    void Dispose() override {
        if (disposed_) return;
        disposed_ = true;
        SetPrimaryTexture(nullptr);
        ::RuntimeTexture *texture = ownedDiffuseTexture_;
        ownedDiffuseTexture_ = nullptr;
        textureHandle_ = 0;
        if (texture) {
            texture->Dispose();
            delete texture;
        }
        ::RuntimeMaterial::Dispose();
    }

    /// <summary>Transfers one successfully uploaded live texture; failed adoption leaves ownership with the caller.</summary>
    bool AdoptDiffuseTexture(::RuntimeTexture *texture, HelTexture handle) {
        if (disposed_ || ownedDiffuseTexture_ || !texture || texture->get_IsDisposed() || !hel_texture_is_live(handle)) return false;
        ownedDiffuseTexture_ = texture;
        textureHandle_ = handle;
        SetPrimaryTexture(texture);
        return true;
    }

    /// <summary>Returns the borrowed handle; draw submission still validates that it has not been retired.</summary>
    HelTexture textureHandle() const { return textureHandle_; }

    /// <summary>Retains cooked opaque colour in 0xRRGGBBAA order.</summary>
    uint32_t baseColor = 0xFFFFFFFFu;
    /// <summary>Explicit native Lambert intent; does not claim the shared metallic-roughness BRDF.</summary>
    bool lambertLit = false;
    /// Explicit X3PM flags. Legacy opaque HELE defaults are shadow-capable.
    bool castsShadows = true;
    bool receivesShadows = true;
    /// <summary>Borrows the existing textureless shared shader artifact when that material ABI was selected.</summary>
    HelShaderProgram program = {};
    /// <summary>Retains the four MeshMaterialV1 pixel constants unchanged.</summary>
    uint32_t pixelConstants[4] = {};
    /// <summary>Builds only the independently validated textureless MeshMaterialV1 variant.</summary>
    static X360RuntimeMaterial *FromShaderAsset(::ShaderMaterialAsset *asset);

private:
    /// <summary>Owns the CPU runtime wrapper until it has retired its fenced GPU allocation.</summary>
    ::RuntimeTexture *ownedDiffuseTexture_ = nullptr;
    /// <summary>Identifies the exact upload owned by the wrapper, or zero for an untextured material.</summary>
    HelTexture textureHandle_ = 0;
    /// <summary>Prevents duplicate texture deletion and duplicate base-container cleanup.</summary>
    bool disposed_ = false;
};

} // namespace helengine::x360
