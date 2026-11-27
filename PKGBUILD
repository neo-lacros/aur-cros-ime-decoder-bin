# Maintainer: Shadichy <shadichy@blisslabs.org>

pkgname=cros-ime-decoder-bin
pkgver=0.1.0
pkgrel=1
pkgdesc='ChromeOS IME decoder shared library and input tools extracted from a ChromeOS rootfs'
arch=('x86_64')
url='https://chromium.googlesource.com/chromiumos/platform2'
license=('custom:chromeos')
depends=('glibc')
makedepends=('python')
options=('!strip')
source=('fix_dt_relr.py')
sha256sums=('SKIP')

prepare() {
    install -Dm755 "${CROS_ROOTFS_SRC}/usr/lib64/libimedecoder.so" "${srcdir}/libimedecoder.so"
    python3 "${srcdir}/fix_dt_relr.py" "${srcdir}/libimedecoder.so" "${srcdir}/libimedecoder.fixed.so"
}

package() {
    install -Dm755 "${srcdir}/libimedecoder.fixed.so" "${pkgdir}/usr/lib/cros-imed/decoders/libimedecoder.so"

    install -dm755 "${pkgdir}/usr/share/chromeos-assets/input_methods"
    cp -a "${CROS_ROOTFS_SRC}/usr/share/chromeos-assets/input_methods/input_tools" "${pkgdir}/usr/share/chromeos-assets/input_methods/input_tools"
}
