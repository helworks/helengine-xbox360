#include <cassert>
#include <cstdio>
#include "X360RuntimeMaterial.hpp"

static unsigned texture_disposals, texture_deletions;
extern "C" int hel_texture_is_live(HelTexture handle) { return handle == 7; }
class CountingTexture final : public RuntimeTexture {
public:
    ~CountingTexture() override { ++texture_deletions; Dispose(); }
    void Dispose() override {
        if (get_IsDisposed()) return;
        ++texture_disposals;
        RuntimeTexture::Dispose();
    }
};
int main() {
    using helengine::x360::X360RuntimeMaterial;
    auto *material = new X360RuntimeMaterial();
    auto *failed_upload = new CountingTexture();
    assert(!material->AdoptDiffuseTexture(failed_upload, 0));
    assert(!material->ResolvePrimaryTexture());
    assert(texture_deletions == 0); // failed adoption retains the caller's ownership
    delete failed_upload;
    auto *disposed_upload = new CountingTexture();
    disposed_upload->Dispose();
    assert(!material->AdoptDiffuseTexture(disposed_upload, 7));
    delete disposed_upload;
    auto *texture = new CountingTexture();
    assert(material->AdoptDiffuseTexture(texture, 7));
    assert(material->ResolvePrimaryTexture() == texture && material->textureHandle() == 7);
    auto *second = new CountingTexture();
    assert(!material->AdoptDiffuseTexture(second, 7));
    delete second;
    material->Dispose(); material->Dispose();
    assert(!material->ResolvePrimaryTexture() && material->textureHandle() == 0);
    assert(material_base_disposals == 1 && texture_disposals == 4 && texture_deletions == 4);
    auto *after_dispose = new CountingTexture();
    assert(!material->AdoptDiffuseTexture(after_dispose, 7));
    delete after_dispose;
    delete material;
    assert(material_base_disposals == 1 && texture_disposals == 5 && texture_deletions == 5);
    { X360RuntimeMaterial empty; }
    assert(material_base_disposals == 2);
    puts("X360_MATERIAL_TEXTURE_OWNERSHIP_PASS failed_upload=caller_owned adopt_once=1 dispose_once=1 delete_once=1");
}
