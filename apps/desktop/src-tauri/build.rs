fn main() {
    // tauri_build embeds the Windows icon resource but does not watch the icon
    // files, so an icon-only change would silently keep the old resource.
    println!("cargo:rerun-if-changed=icons/icon.ico");
    println!("cargo:rerun-if-changed=icons/icon.png");
    tauri_build::build()
}
