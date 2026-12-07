#pragma once
#include "RuntimeTexture.hpp"
inline unsigned material_base_disposals = 0;
/* Handwritten host seam: primary texture is borrowed and base Dispose is not idempotent. */
class RuntimeMaterial {
public:
    virtual ~RuntimeMaterial() = default;
    virtual void Dispose() { ++material_base_disposals; texture_ = nullptr; }
    void SetPrimaryTexture(RuntimeTexture *texture) { texture_ = texture; }
    RuntimeTexture *ResolvePrimaryTexture() const { return texture_; }
private:
    RuntimeTexture *texture_ = nullptr;
};
