using System.Globalization;
using helengine.baseplatform.Requests;
using helengine.baseplatform.Results;

namespace helengine.x360.builder;

/// <summary>
/// Cooks opaque unlit materials with an optional diffuse texture into the platform material payload.
/// </summary>
/// <remarks>
/// Everything this target cannot draw yet is rejected with a message naming the material,
/// rather than approximated. A texture silently dropped or a translucent material silently
/// made opaque produces a scene that looks almost right, which is harder to diagnose than a
/// build that stops and says which material it could not cook.
/// </remarks>
public sealed class Xbox360MaterialCooker {
    /// <summary>Validates the requested material against the schema and serializes the cooked payload.</summary>
    /// <param name="request">Material identity, schema id and resolved field values supplied by the editor.</param>
    /// <returns>The serialized platform material bytes with no shader dependencies.</returns>
    public PlatformMaterialCookResult Cook(PlatformMaterialCookRequest request) {
        if (request == null) throw new ArgumentNullException(nameof(request));
        if (!string.Equals(request.TargetPlatformId, "x360", StringComparison.OrdinalIgnoreCase)) {
            throw new InvalidOperationException($"The Xbox 360 builder cannot cook materials for target platform '{request.TargetPlatformId}'.");
        }
        bool meshShader = string.Equals(request.SchemaId, Xbox360MaterialSchemaIds.MeshShaderSchemaId, StringComparison.OrdinalIgnoreCase);
        if (!meshShader && !string.Equals(request.SchemaId, Xbox360MaterialSchemaIds.OpaqueSchemaId, StringComparison.OrdinalIgnoreCase)) {
            throw new InvalidOperationException($"The Xbox 360 builder does not support material schema '{request.SchemaId}'.");
        }

        string texture = Resolve(request.FieldValues, Xbox360MaterialSchemaIds.TextureRelativePathFieldId);
        if (meshShader && texture.Length != 0) {
            throw new InvalidOperationException($"Xbox 360 MeshMaterialV1 is textureless; '{request.MaterialRelativePath}' requested a texture binding.");
        }
        if (texture.Length != 0) texture = Xbox360ContentStager.NormalizeRelativePath(texture);

        string lighting = Resolve(request.FieldValues, Xbox360MaterialSchemaIds.LightingModeFieldId, Xbox360MaterialSchemaIds.UnlitLightingMode);
        bool lit = string.Equals(lighting, Xbox360MaterialSchemaIds.LitLightingMode, StringComparison.OrdinalIgnoreCase);
        if ((!lit && !string.Equals(lighting, Xbox360MaterialSchemaIds.UnlitLightingMode, StringComparison.OrdinalIgnoreCase)) || (lit && meshShader)) {
            throw new InvalidOperationException($"Xbox 360 opaque materials support unlit or Lambert lit; MeshMaterialV1 stays unlit. '{request.MaterialRelativePath}' requested '{lighting}'.");
        }

        string transparency = Resolve(request.FieldValues, Xbox360MaterialSchemaIds.TransparencyFieldId, Xbox360MaterialSchemaIds.OpaqueTransparency);
        if (!string.Equals(transparency, Xbox360MaterialSchemaIds.OpaqueTransparency, StringComparison.OrdinalIgnoreCase)) {
            throw new InvalidOperationException($"The Xbox 360 backend writes no blend state yet, so '{request.MaterialRelativePath}' must be opaque; it requested '{transparency}'.");
        }

        ParseColor(Resolve(request.FieldValues, Xbox360MaterialSchemaIds.BaseColorFieldId, "#FFFFFFFF"), out byte r, out byte g, out byte b, out byte a);
        if (a != 255) {
            throw new InvalidOperationException($"The Xbox 360 opaque schema requires an alpha of FF; '{request.MaterialRelativePath}' has alpha {a:X2}.");
        }

        if (meshShader) {
            var dependency = new PlatformShaderDependency(
                Resolve(request.FieldValues, Xbox360MaterialSchemaIds.ShaderAssetFieldId),
                Resolve(request.FieldValues, Xbox360MaterialSchemaIds.VertexProgramFieldId),
                Resolve(request.FieldValues, Xbox360MaterialSchemaIds.PixelProgramFieldId),
                Xbox360MaterialSchemaIds.MeshVariant);
            _ = Xbox360ShaderArtifactCooker.RelativePath(dependency);
            byte[] color = new byte[16];
            float[] channels = [r / 255f, g / 255f, b / 255f, 1f];
            for (int i = 0; i < 4; i++)
                System.Buffers.Binary.BinaryPrimitives.WriteSingleLittleEndian(color.AsSpan(i * 4, 4), channels[i]);
            using var material = new helengine.ShaderMaterialAsset {
                Id = request.MaterialAssetId,
                ShaderAssetId = dependency.ShaderAssetId,
                VertexProgram = dependency.VertexProgramName,
                PixelProgram = dependency.PixelProgramName,
                Variant = dependency.VariantName,
                CastsShadows = false,
                ReceivesShadows = false,
                ConstantBuffers = [helengine.MaterialConstantBufferAsset.Create("Material", color)]
            };
            return new PlatformMaterialCookResult(helengine.ShaderMaterialAssetBinarySerializer.SerializeToBytes(material), [dependency]);
        }

        // MeshMaterialV1 returned above: its shader ABI and fixed false flags are unchanged.
        bool envelope = request.FieldValues.ContainsKey(Xbox360MaterialSchemaIds.CastsShadowsFieldId) ||
                        request.FieldValues.ContainsKey(Xbox360MaterialSchemaIds.ReceivesShadowsFieldId);
        bool casts = ResolveShadowFlag(request.FieldValues, Xbox360MaterialSchemaIds.CastsShadowsFieldId);
        bool receives = ResolveShadowFlag(request.FieldValues, Xbox360MaterialSchemaIds.ReceivesShadowsFieldId);

        helengine.PlatformMaterialAsset cooked = new() {
            Id = request.MaterialAssetId,
            RendererFamilyId = Xbox360MaterialSchemaIds.RendererFamilyId,
            TextureRelativePath = texture,
            DoubleSided = false,
            UseVertexColor = false,
            Lit = lit,
            BaseColorR = r,
            BaseColorG = g,
            BaseColorB = b,
            BaseColorA = a
        };
        byte[] body = helengine.files.AssetSerializer.SerializeToBytes(cooked, request.NumericPolicy);
        if (!envelope) return new PlatformMaterialCookResult(body, []);
        // X360-owned envelope. The official policy-specific HELE body remains byte-identical.
        if (body.Length < 1 || body.Length > 1024 * 1024)
            throw new InvalidOperationException("Xbox 360 opaque shadow material body must be 1..1048576 bytes.");
        byte[] bytes = new byte[12 + body.Length];
        bytes[0] = 0x58; bytes[1] = 0x33; bytes[2] = 0x50; bytes[3] = 0x4D; // X3PM
        bytes[4] = 1;
        bytes[5] = (byte)((casts ? 1 : 0) | (receives ? 2 : 0));
        // bytes6..7 remain zero; inner length is always U32LE, independent of numeric policy.
        System.Buffers.Binary.BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8, 4), (uint)body.Length);
        body.CopyTo(bytes, 12);
        return new PlatformMaterialCookResult(bytes, []);
    }

    /// <summary>Defaults absent shadow fields to true; explicit malformed values are rejected.</summary>
    static bool ResolveShadowFlag(IReadOnlyDictionary<string, string> values, string key) {
        if (!values.TryGetValue(key, out string value)) return true;
        if (!bool.TryParse(value?.Trim(), out bool flag))
            throw new InvalidOperationException($"Xbox 360 opaque material field '{key}' must be true or false.");
        return flag;
    }

    /// <summary>Returns the trimmed field value, or the fallback when the field is absent or blank.</summary>
    static string Resolve(IReadOnlyDictionary<string, string> values, string key, string fallback = "") {
        if (values == null) throw new ArgumentNullException(nameof(values));
        return values.TryGetValue(key, out string value) && !string.IsNullOrWhiteSpace(value) ? value.Trim() : fallback;
    }

    /// <summary>Parses #RRGGBB or #RRGGBBAA into channels, defaulting alpha to opaque.</summary>
    static void ParseColor(string value, out byte r, out byte g, out byte b, out byte a) {
        if (string.IsNullOrWhiteSpace(value)) {
            throw new InvalidOperationException("An Xbox 360 material needs a base color.");
        }
        string normalized = value.Trim();
        if (normalized.StartsWith('#')) {
            normalized = normalized[1..];
        }
        if (normalized.Length == 6) {
            normalized += "FF";
        }
        if (normalized.Length != 8) {
            throw new InvalidOperationException($"Color '{value}' must use #RRGGBB or #RRGGBBAA format.");
        }
        try {
            r = byte.Parse(normalized.AsSpan(0, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            g = byte.Parse(normalized.AsSpan(2, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            b = byte.Parse(normalized.AsSpan(4, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            a = byte.Parse(normalized.AsSpan(6, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        } catch (FormatException exception) {
            throw new InvalidOperationException($"Color '{value}' contains invalid hexadecimal channels.", exception);
        }
    }
}
