// SPDX-License-Identifier: MIT

//go:build !windows

package main

import "os"

func sizeSparseFixture(f *os.File, size int64) error {
	return f.Truncate(size)
}
