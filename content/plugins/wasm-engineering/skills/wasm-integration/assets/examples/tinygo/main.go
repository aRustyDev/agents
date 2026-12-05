package main

//go:wasmexport add
func add(left, right int32) int32 {
	return left + right
}

func main() {}
