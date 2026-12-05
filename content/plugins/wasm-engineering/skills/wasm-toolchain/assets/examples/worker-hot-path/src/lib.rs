const INPUT_LIMIT: usize = 256 * 1024;
static mut INPUT: [u8; INPUT_LIMIT] = [0; INPUT_LIMIT];

#[unsafe(no_mangle)]
pub extern "C" fn input_pointer() -> *mut u8 {
    (&raw mut INPUT).cast()
}

#[unsafe(no_mangle)]
pub extern "C" fn count_warn_lines(length: u32) -> i32 {
    if length as usize > INPUT_LIMIT {
        return -1;
    }
    // The host writes this instance's input before the call.
    let bytes = unsafe { std::slice::from_raw_parts(input_pointer(), length as usize) };
    bytes.split(|byte| *byte == b'\n')
        .filter(|line| line.starts_with(b"WARN "))
        .count() as i32
}
