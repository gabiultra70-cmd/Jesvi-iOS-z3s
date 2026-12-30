// SPDX-License-Identifier: MIT
package main

import (
	"fmt"
	"os"
	"syscall"
	"testing"
)

// These files model phone partitions in t.TempDir(). Mark them sparse before
// setting EOF or writing a tail marker. Truncate alone can reserve over 125 GB
// on NTFS. Refuse the test on volumes that cannot support sparse files.
func sizeSparseFixture(f *os.File, size int64) error {
	const fsctlSetSparse = (9 << 16) | (49 << 2) // FSCTL_SET_SPARSE in winioctl.h
	var returned uint32
	if err := syscall.DeviceIoControl(syscall.Handle(f.Fd()), fsctlSetSparse, nil, 0,
		nil, 0, &returned, nil); err != nil {
		return fmt.Errorf("mark %s as a sparse recovery fixture: %w", f.Name(), err)
	}
	return f.Truncate(size)
}

func TestWindowsRecoveryFixtureIsSparse(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "partition")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	if err := sizeSparseFixture(f, 1<<20); err != nil {
		t.Fatal(err)
	}
	var info syscall.ByHandleFileInformation
	if err := syscall.GetFileInformationByHandle(syscall.Handle(f.Fd()), &info); err != nil {
		t.Fatal(err)
	}
	const fileAttributeSparseFile = 0x200
	if info.FileAttributes&fileAttributeSparseFile == 0 || info.FileSizeLow != 1<<20 {
		t.Fatalf("expected a sparse 1 MiB test partition, got %#v", info)
	}
}
