#pragma once
/* Handwritten host seam: just the virtual lifetime contract used by the native material. */
class RuntimeTexture {
public:
    virtual ~RuntimeTexture() = default;
    virtual void Dispose() { disposed_ = true; }
    bool get_IsDisposed() const { return disposed_; }
private:
    bool disposed_ = false;
};
