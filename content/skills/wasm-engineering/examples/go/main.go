package main

//go:wasmimport fixture invoke
func invoke()

func main() {
	invoke()
}

//go:wasmexport add
func add(left, right int32) int32 {
	return left + right
}
