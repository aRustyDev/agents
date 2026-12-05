use std::sync::atomic::{AtomicU32, Ordering};

const MAX_BYTES: u32 = 4096;
static OUTSTANDING: AtomicU32 = AtomicU32::new(0);

#[unsafe(no_mangle)]
pub extern "C" fn allocate(len: u32) -> *mut u8 {
    if !(1..=MAX_BYTES).contains(&len) {
        return std::ptr::null_mut();
    }
    let buffer = vec![0u8; len as usize].into_boxed_slice();
    OUTSTANDING.fetch_add(1, Ordering::Relaxed);
    Box::into_raw(buffer).cast::<u8>()
}

#[unsafe(no_mangle)]
pub extern "C" fn outstanding_allocations() -> u32 {
    OUTSTANDING.load(Ordering::Relaxed)
}

/// The caller transfers back one live pointer and its original byte length.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn release(ptr: *mut u8, len: u32) {
    let slice = std::ptr::slice_from_raw_parts_mut(ptr, len as usize);
    unsafe { drop(Box::from_raw(slice)) };
    OUTSTANDING.fetch_sub(1, Ordering::Relaxed);
}

/// The input stays caller-owned. A non-null result transfers another allocation.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn transform(ptr: *const u8, len: u32, mode: u32) -> *mut u8 {
    let input = unsafe { std::slice::from_raw_parts(ptr, len as usize) };
    if std::str::from_utf8(input).is_err() {
        return std::ptr::null_mut();
    }
    if mode == 1 && core::arch::wasm32::memory_grow::<0>(1) == usize::MAX {
        return std::ptr::null_mut();
    }
    let result = allocate(len);
    if !result.is_null() {
        let output = unsafe { std::slice::from_raw_parts_mut(result, len as usize) };
        for (target, value) in output.iter_mut().zip(input) {
            *target = value.to_ascii_uppercase();
        }
        if mode == 2 {
            output[0] = 0xff;
        }
    }
    result
}
