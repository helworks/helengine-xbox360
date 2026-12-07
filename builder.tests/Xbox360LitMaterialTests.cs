using helengine;
using helengine.baseplatform.Requests;
namespace helengine.x360.builder.tests;
public sealed class Xbox360LitMaterialTests {
    [Theory]
    [InlineData(16)] [InlineData(32)] [InlineData(64)]
    public void LitTexturePreservesIntentBindingAlbedoAndNumericPolicy(int bits) {
        NumericPrecisionPolicy policy = new(bits,bits);
        var fields = new Dictionary<string,string> { ["lighting-mode"]="lit", ["texture-relative-path"]="cooked/imported/cube.hetex",["base-color"]="#123456FF" };
        var result = new Xbox360MaterialCooker().Cook(new PlatformMaterialCookRequest("lit", "materials/cube.hasset","x360","release","x360-unlit",Xbox360MaterialSchemaIds.OpaqueSchemaId,fields,numericPolicy:policy));
        using MemoryStream stream = new(result.CookedMaterialBytes);
        var material=Assert.IsType<PlatformMaterialAsset>(PackagedAssetBinarySerializer.Deserialize(stream,policy));
        Assert.True(material.Lit);Assert.Equal("cooked/imported/cube.hetex",material.TextureRelativePath);
        Assert.Equal((byte)0x12,material.BaseColorR);Assert.Equal((byte)0x34,material.BaseColorG);Assert.Equal((byte)0x56,material.BaseColorB);
        Assert.False(material.DoubleSided);Assert.False(material.UseVertexColor);Assert.Empty(result.ReferencedShaderDependencies);
    }
    [Fact]
    public void MeshMaterialV1StillRejectsLitIntent() {
        var fields = new Dictionary<string,string> { ["lighting-mode"]="lit",["shader-asset-id"]="shader",["vertex-program"]="VS",["pixel-program"]="PS" };
        var request=new PlatformMaterialCookRequest("mesh","materials/mesh.hasset","x360","release","x360-unlit",Xbox360MaterialSchemaIds.MeshShaderSchemaId,fields,numericPolicy:NumericPrecisionPolicy.Default);
        Assert.Throws<InvalidOperationException>(()=>new Xbox360MaterialCooker().Cook(request));
    }
}
