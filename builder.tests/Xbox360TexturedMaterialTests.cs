using helengine;
using helengine.baseplatform.Requests;

namespace helengine.x360.builder.tests;

/// <summary>Verifies the bounded opaque/unlit textured material contract independently of shared mesh shaders.</summary>
public sealed class Xbox360TexturedMaterialTests {
    /// <summary>Preserves the cooked texture reference, base colour and exact target numeric envelope.</summary>
    [Theory]
    [InlineData(16)]
    [InlineData(32)]
    [InlineData(64)]
    public void OpaqueUnlitTexturePreservesBindingAndTargetPolicy(int bits) {
        NumericPrecisionPolicy policy = new(bits, bits);
        Dictionary<string, string> fields = new() {
            ["texture-relative-path"] = "cooked/imported/cube00.hetex", ["base-color"] = "#123456FF"
        };
        var result = new Xbox360MaterialCooker().Cook(Request(fields, policy));
        using MemoryStream stream = new(result.CookedMaterialBytes);
        PlatformMaterialAsset material = Assert.IsType<PlatformMaterialAsset>(PackagedAssetBinarySerializer.Deserialize(stream, policy));
        Assert.Equal("cooked/imported/cube00.hetex", material.TextureRelativePath);
        Assert.Equal((byte)0x12, material.BaseColorR);
        Assert.Equal((byte)0x34, material.BaseColorG);
        Assert.Equal((byte)0x56, material.BaseColorB);
        Assert.False(material.Lit);
        Assert.False(material.DoubleSided);
        Assert.False(material.UseVertexColor);
        Assert.Empty(result.ReferencedShaderDependencies);
    }

    /// <summary>Keeps unsupported lighting, blending and alpha explicit instead of approximating textured materials.</summary>
    [Theory]
    [InlineData("lighting-mode", "unknown")]
    [InlineData("transparency", "blend")]
    [InlineData("base-color", "#FFFFFF80")]
    public void UnsupportedMaterialStateStillFails(string field, string value) {
        Dictionary<string, string> fields = new() { ["texture-relative-path"] = "cooked/imported/cube00.hetex", [field] = value };
        Assert.Throws<InvalidOperationException>(() => new Xbox360MaterialCooker().Cook(Request(fields, NumericPrecisionPolicy.Default)));
    }

    /// <summary>Rejects paths which cannot name a canonical file inside the packaged content archive.</summary>
    [Theory]
    [InlineData("../outside.hetex")]
    [InlineData("/outside.hetex")]
    [InlineData("C:/outside.hetex")]
    public void UnsafeTextureReferenceFails(string path) {
        Assert.Throws<InvalidOperationException>(() => new Xbox360MaterialCooker().Cook(Request(
            new Dictionary<string, string> { ["texture-relative-path"] = path }, NumericPrecisionPolicy.Default)));
    }

    /// <summary>Does not expand the approved textureless shared shader ABI when legacy opaque materials gain textures.</summary>
    [Fact]
    public void MeshMaterialV1StillRejectsTextureBinding() {
        var request = new PlatformMaterialCookRequest("material", "materials/cube.hasset", "x360", "release", "x360-unlit",
            Xbox360MaterialSchemaIds.MeshShaderSchemaId, new Dictionary<string, string> { ["texture-relative-path"] = "cooked/imported/cube00.hetex" },
            numericPolicy: NumericPrecisionPolicy.Default);
        Assert.Contains("MeshMaterialV1", Assert.Throws<InvalidOperationException>(() => new Xbox360MaterialCooker().Cook(request)).Message);
    }

    /// <summary>Creates an ordinary opaque material request without invoking the shader compiler or native SDK.</summary>
    static PlatformMaterialCookRequest Request(Dictionary<string, string> fields, NumericPrecisionPolicy policy) =>
        new("material", "materials/cube.hasset", "x360", "release", "x360-unlit", Xbox360MaterialSchemaIds.OpaqueSchemaId, fields,
            numericPolicy: policy);
}
