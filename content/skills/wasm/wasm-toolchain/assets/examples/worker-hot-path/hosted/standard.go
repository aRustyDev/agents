//go:build !tinygo

package main

//go:wasmimport fixture invoke
func invoke()

func main() { invoke() }
