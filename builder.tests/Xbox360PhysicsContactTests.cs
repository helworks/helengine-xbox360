using Xunit;
using helengine.baseplatform.Manifest;
using helengine.x360.builder;

/// <summary>Guards the curated contact subset without enabling unqualified features.</summary>
public sealed class Xbox360PhysicsContactTests {
    /// <summary>Accepts each contact kernel used by the three curated scenes.</summary>
    [Theory]
    [InlineData("physics3d.box_box_contact")]
    [InlineData("physics3d.sphere_sphere_contact")]
    [InlineData("physics3d.sphere_box_contact")]
    public void AcceptsCuratedContacts(string feature) {
        new Xbox360SceneCompatibilityValidator().Validate(CreateManifest(feature, "main"));
    }

    /// <summary>Retains the rejection of contact kernels not qualified by this change.</summary>
    [Theory]
    [InlineData("physics3d.capsule_contact")]
    [InlineData("physics3d.triangle_mesh_contact")]
    [InlineData("physics3d.unknown")]
    public void RejectsUnqualifiedContacts(string feature) {
        Assert.Throws<InvalidOperationException>(() => new Xbox360SceneCompatibilityValidator().Validate(CreateManifest(feature, "main")));
    }

    /// <summary>Retains the existing mesh feature and startup-scene guard.</summary>
    [Fact]
    public void PreservesRenderingAndStartupValidation() {
        new Xbox360SceneCompatibilityValidator().Validate(CreateManifest("mesh", "main"));
        Assert.Throws<InvalidOperationException>(() => new Xbox360SceneCompatibilityValidator().Validate(CreateManifest("mesh", "missing")));
    }

    /// <summary>Creates a real SDK manifest with one scene and one feature requirement.</summary>
    static PlatformBuildManifest CreateManifest(string feature, string startup) {
        return new PlatformBuildManifest(1, "demodisc", "1", "1", "x360", "1", startup,
            [new("main", "Main", "scenes/main.helen", [], [])], [], [], [], [], new("x360", []), [],
            new([new PlatformBuildRequiredRuntimeFeature(feature, default, "physics-scene", "Curated contact requirement")]));
    }
}
