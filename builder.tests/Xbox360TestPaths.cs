namespace helengine.x360.builder.tests;

/// <summary>Explicit source/fixture and artifact locations for canonical out-of-tree test builds.</summary>
internal static class Xbox360TestPaths {
    internal static string RepositoryRoot() {
        string configured = Environment.GetEnvironmentVariable("HELENGINE_X360_TEST_REPOSITORY_ROOT");
        if (!string.IsNullOrWhiteSpace(configured)) {
            string root = Path.GetFullPath(configured);
            if (!File.Exists(Path.Combine(root,"builder","Xbox360PlatformAssetBuilder.cs")) ||
                !File.Exists(Path.Combine(root,"tests","shaders","fixtures","transform_vs.hlsl")))
                throw new DirectoryNotFoundException("Configured Xbox360 test repository lacks actual source fixtures.");
            return root;
        }
        for (DirectoryInfo current = new(AppContext.BaseDirectory); current != null; current=current.Parent)
            if (File.Exists(Path.Combine(current.FullName,"builder","Xbox360PlatformAssetBuilder.cs"))) return current.FullName;
        throw new DirectoryNotFoundException("Set HELENGINE_X360_TEST_REPOSITORY_ROOT for an out-of-tree test build.");
    }
    internal static string NewOutput(string name) {
        string root=Environment.GetEnvironmentVariable("HELENGINE_TEST_OUTPUT_ROOT");
        if (string.IsNullOrWhiteSpace(root) || !Path.IsPathFullyQualified(root))
            throw new InvalidOperationException("HELENGINE_TEST_OUTPUT_ROOT must name the owned active test output.");
        string output=Path.Combine(root,name,Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(output);
        return output;
    }
}
