package main

import "unsafe"

var input [256 * 1024]byte

//go:wasmexport input_pointer
func inputPointer() uint32 {
	return uint32(uintptr(unsafe.Pointer(&input[0])))
}

//go:wasmexport count_warn_lines
func countWarnLines(length uint32) int32 {
	if length > uint32(len(input)) {
		return -1
	}
	data := input[:length]
	var count int32
	for start := 0; start < len(data); {
		if len(data)-start >= 5 && data[start] == 'W' && data[start+1] == 'A' &&
			data[start+2] == 'R' && data[start+3] == 'N' && data[start+4] == ' ' {
			count++
		}
		for start < len(data) && data[start] != '\n' {
			start++
		}
		start++
	}
	return count
}
