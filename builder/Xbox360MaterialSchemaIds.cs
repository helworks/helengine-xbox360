namespace helengine.x360.builder;

/// <summary>
/// Identifiers shared by the Xbox 360 material schema, its cooker and the renderer that
/// consumes the cooked bytes. They live in one place because a mismatch between the schema
/// the editor offers and the schema the cooker accepts is silent until an author picks the
/// field that was never wired up.
/// </summary>
public static class Xbox360MaterialSchemaIds {
    /// <summary>Graphics profile the schema belongs to.</summary>
    public const string RendererFamilyId = "x360-unlit";

    /// <summary>Opaque unlit material schema with an optional clamp/linear, single-level diffuse texture.</summary>
    public const string OpaqueSchemaId = "x360-opaque-unlit";

    public const string MeshShaderSchemaId = "x360-mesh-shader-v1";
    public const string ShaderAssetFieldId = "shader-asset-id";
    public const string VertexProgramFieldId = "vertex-program";
    public const string PixelProgramFieldId = "pixel-program";
    public const string MeshVariant = "MeshMaterialV1";

    /// <summary>Base colour field, the one value the renderer reads today.</summary>
    public const string BaseColorFieldId = "base-color";

    /// <summary>Content-relative path of the optional cooked diffuse texture consumed by opaque/unlit materials.</summary>
    public const string TextureRelativePathFieldId = "texture-relative-path";

    /// <summary>Lighting mode field.</summary>
    public const string LightingModeFieldId = "lighting-mode";

    /// <summary>Default lighting mode; keeps existing opaque materials and interface draws unlit.</summary>
    public const string UnlitLightingMode = "unlit";

    /// <summary>Opaque diffuse Lambert lighting with one directional light and ambient.</summary>
    public const string LitLightingMode = "lit";

    /// <summary>Opaque material directional-shadow participation; defaults true.</summary>
    public const string CastsShadowsFieldId = "casts-shadows";

    /// <summary>Opaque material directional-shadow reception; defaults true.</summary>
    public const string ReceivesShadowsFieldId = "receives-shadows";

    /// <summary>Transparency field.</summary>
    public const string TransparencyFieldId = "transparency";

    /// <summary>Only transparency implemented: the backend writes no blend state yet.</summary>
    public const string OpaqueTransparency = "opaque";
}
