using System.Buffers.Binary;
using helengine;
using helengine.baseplatform.Definitions;
using helengine.baseplatform.Requests;

namespace helengine.x360.builder.tests;

/// <summary>Verifies the X360-owned shadow envelope without changing the shared material ABI.</summary>
public sealed class Xbox360ShadowMaterialTests {
    /// <summary>All opaque flag pairs preserve the exact official policy-specific body.</summary>
    [Theory]
    [InlineData(16)]
    [InlineData(32)]
    [InlineData(64)]
    public void OpaqueFlagsPreserveInnerPolicyBytes(int bits) {
        foreach (bool casts in new[] { false, true }) foreach (bool receives in new[] { false, true }) {
            var fields = Fields();
            byte[] legacy = Cook(fields, bits);
            fields[Xbox360MaterialSchemaIds.CastsShadowsFieldId] = casts.ToString();
            fields[Xbox360MaterialSchemaIds.ReceivesShadowsFieldId] = receives.ToString();
            byte[] bytes = Cook(fields, bits);
            Assert.Equal(legacy.Length + 12, bytes.Length);
            Assert.Equal(new byte[] { 0x58, 0x33, 0x50, 0x4D }, bytes[..4]);
            Assert.Equal((byte)1, bytes[4]);
            Assert.Equal((byte)((casts ? 1 : 0) | (receives ? 2 : 0)), bytes[5]);
            Assert.Equal((byte)0, bytes[6]); Assert.Equal((byte)0, bytes[7]);
            Assert.Equal((uint)legacy.Length, BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(8, 4)));
            Assert.Equal(legacy, bytes[12..]);
            using var stream = new MemoryStream(bytes, 12, bytes.Length - 12, false);
            var material = Assert.IsType<PlatformMaterialAsset>(PackagedAssetBinarySerializer.Deserialize(stream, new NumericPrecisionPolicy(bits, bits)));
            Assert.True(material.Lit); Assert.Equal("cooked/test.hetex", material.TextureRelativePath);
            Assert.Equal("material", material.Id); Assert.Equal((byte)0x12, material.BaseColorR);
        }
    }

    /// <summary>An absent participation flag stays true while the explicit opt-out is retained.</summary>
    [Theory]
    [InlineData("casts-shadows", 2)]
    [InlineData("receives-shadows", 1)]
    public void OneOptoutKeepsOtherDefaultTrue(string key, int flags) {
        var fields = Fields(); fields[key] = "false";
        Assert.Equal((byte)flags, Cook(fields, 32)[5]);
    }

    /// <summary>Malformed explicit values cannot silently revert to the true default.</summary>
    [Theory]
    [InlineData("bad")]
    [InlineData("")]
    [InlineData(" ")]
    [InlineData("1")]
    [InlineData("0")]
    public void InvalidExplicitBooleanFails(string value) {
        foreach (string key in new[] { "casts-shadows", "receives-shadows" }) {
            var fields = Fields(); fields[key] = value;
            Assert.Throws<InvalidOperationException>(() => Cook(fields, 32));
        }
    }

    /// <summary>The editor-facing opaque fields are Boolean defaults, not fields on MeshMaterialV1.</summary>
    [Fact]
    public void SchemaDefaultsAreTrueAndMeshSchemaIsUnchanged() {
        var schemas = Xbox360PlatformDefinitionFactory.Create().MaterialSchemas;
        var opaque = schemas.Single(s => s.SchemaId == Xbox360MaterialSchemaIds.OpaqueSchemaId);
        var mesh = schemas.Single(s => s.SchemaId == Xbox360MaterialSchemaIds.MeshShaderSchemaId);
        foreach (string key in new[] { "casts-shadows", "receives-shadows" }) {
            var field = Assert.Single(opaque.Fields, f => f.FieldId == key);
            Assert.Equal(PlatformMaterialFieldKind.Boolean, field.FieldKind);
            Assert.Equal("true", field.DefaultValue); Assert.True(field.Required);
            Assert.DoesNotContain(mesh.Fields, f => f.FieldId == key);
        }
    }

    /// <summary>Opaque flags never wrap or expand the textureless compiled mesh material ABI.</summary>
    [Fact]
    public void MeshV1BytesAndFalseFlagsArePreserved() {
        var fields = new Dictionary<string, string> { ["shader-asset-id"] = "mesh-material", ["vertex-program"] = "mesh.vs", ["pixel-program"] = "mesh.ps", ["base-color"] = "#804020FF" };
        var cooker = new Xbox360MaterialCooker();
        PlatformMaterialCookRequest Request() => new("material", "materials/mesh", "x360", "release", "x360-unlit", Xbox360MaterialSchemaIds.MeshShaderSchemaId, fields, numericPolicy: NumericPrecisionPolicy.Default);
        byte[] original = cooker.Cook(Request()).CookedMaterialBytes;
        fields["casts-shadows"] = "true"; fields["receives-shadows"] = "true";
        byte[] actual = cooker.Cook(Request()).CookedMaterialBytes;
        Assert.Equal(original, actual);
        using var stream = new MemoryStream(actual);
        using var material = ShaderMaterialAssetBinarySerializer.Deserialize(stream);
        Assert.False(material.CastsShadows); Assert.False(material.ReceivesShadows);
        Assert.Equal("MeshMaterialV1", material.Variant);
    }

    static Dictionary<string, string> Fields() => new() { ["lighting-mode"] = "lit", ["base-color"] = "#123456FF", ["texture-relative-path"] = "cooked/test.hetex" };
    static byte[] Cook(Dictionary<string, string> fields, int bits) => new Xbox360MaterialCooker().Cook(new("material", "materials/test", "x360", "release", "x360-unlit", Xbox360MaterialSchemaIds.OpaqueSchemaId, fields, numericPolicy: new NumericPrecisionPolicy(bits, bits))).CookedMaterialBytes;
}
