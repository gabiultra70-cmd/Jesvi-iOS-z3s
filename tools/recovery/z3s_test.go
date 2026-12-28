// SPDX-License-Identifier: MIT
package main

import (
	"archive/zip"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestZ3SRestorePlan(t *testing.T) {
	c := z3sRestoreConfig(t)
	head := make([]byte, lpRegion)
	copy(head[32:], "NXSB")
	backup := make([]byte, 4096+lpRegion)
	read := func(offset int64, n int) ([]byte, error) {
		switch {
		case offset == 0 && n == len(head):
			return head, nil
		case offset == c.StashOffset && n == len(backup):
			return backup, nil
		}
		return nil, io.ErrUnexpectedEOF
	}
	fallback, _, err := restoreMap(c, read)
	if err != nil {
		t.Fatal(err)
	}
	layout, err := parseLP(fallback)
	if err != nil || !layout.onlyPlaceholders() {
		t.Fatal("invalid fallback", err)
	}
	// A valid backup retains the device's reserved sector.
	layout.Reserved[0] = 123
	setBackup := func() {
		data, err := layout.encode()
		if err != nil {
			t.Fatal(err)
		}
		backup = encodeStash(data, c.Partitions["super"])
	}
	setBackup()
	saved, _, err := restoreMap(c, read)
	if err != nil || saved[0] != 123 {
		t.Fatal("valid backup ignored", err)
	}
	refuse := func(reason string) {
		t.Helper()
		if data, _, err := restoreMap(c, read); err == nil || data != nil {
			t.Errorf("unsafe plan for %s", reason)
		}
	}
	backup[8192] ^= 1
	refuse("damaged backup")
	backup = nil
	refuse("unreadable backup")
	layout.Devices[0].Alignment = 524288
	setBackup()
	refuse("other alignment")
	layout.Devices[0].Alignment = 1048576
	layout.Extents[0].Data = uint64(c.StashOffset/lpSector) - 1
	setBackup()
	refuse("map backup inside a live Android extent")
	head = fallback
	if data, _, err := restoreMap(c, read); err != nil || data != nil {
		t.Fatal("already restored map was not a no-op", err)
	}
	for _, change := range []func(*lpMetadata){
		func(m *lpMetadata) { m.Partitions[0].Group = 0 },
		func(m *lpMetadata) { m.Partitions[0].Attributes = 0 },
		func(m *lpMetadata) { m.Extents[0].Data = m.Extents[1].Data },
		func(m *lpMetadata) { m.Extents[0].Type = 1 },
	} {
		mock := c.AndroidSuper.metadata(c.Partitions["super"]).withPlaceholders()
		change(mock)
		head, err = mock.encode()
		if err != nil {
			t.Fatal(err)
		}
		refuse("different volumes with the same names and sizes")
	}
}

// Optional local, read-only comparison with an SM-G988B Android OTA template.
// The small liblp image has one geometry and one header, without the device's
// reserved sector or redundant slots. Never copy the ROM into the repository.
func TestZ3SLocalAndroidTemplate(t *testing.T) {
	path := os.Getenv("JESVI_Z3S_ROM_ZIP")
	if path == "" {
		t.Skip("no local Android OTA provided")
	}
	archive, err := zip.OpenReader(path)
	if err != nil {
		t.Fatal(err)
	}
	defer archive.Close()
	f, err := archive.Open("unsparse_super_empty.img")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, lpGeometrySize+65537))
	if err != nil || len(data) <= lpGeometrySize || len(data) > lpGeometrySize+65536 {
		t.Fatal("unexpected liblp image", err)
	}
	region := make([]byte, lpRegion)
	copy(region[lpReserved:], data[:lpGeometrySize])
	copy(region[lpReserved+2*lpGeometrySize:], data[lpGeometrySize:])
	m, err := parseLP(region)
	if err != nil {
		t.Fatal(err)
	}
	c := z3sRestoreConfig(t)
	if err = checkZ3SMap(m, c); err != nil {
		t.Fatal(err)
	}
	got, err := m.emptied().withPlaceholders().encode()
	if err != nil {
		t.Fatal(err)
	}
	want, err := c.AndroidSuper.metadata(c.Partitions["super"]).withPlaceholders().encode()
	if err != nil || !bytes.Equal(got, want) {
		t.Fatal("Restore geometry differs from Android OTA", err)
	}
}

func loadZ3S(t *testing.T, name string, into any) {
	t.Helper()
	data, err := os.ReadFile(filepath.Join("..", "..", "devices", "exynos990", "z3s", name))
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(data, into); err != nil {
		t.Fatal(err)
	}
}

func z3sRestoreConfig(t *testing.T) Config {
	t.Helper()
	var device struct {
		Models, Bootloaders []string
		Products            []string `json:"recovery_products"`
		Partitions          map[string]int64
		Splash              int64 `json:"splash_partition_bytes"`
		Layout              struct {
			Max int64 `json:"system_max_bytes"`
		}
	}
	var android struct {
		Super AndroidSuper `json:"android_super"`
		Stash int64        `json:"android_stash_offset"`
	}
	loadZ3S(t, "device.json", &device)
	loadZ3S(t, "android.json", &android)
	c := Config{Schema: 2, Device: "z3s", Action: "restore", Mode: "restore", Models: device.Models,
		Bootloaders: device.Bootloaders, Products: device.Products, SystemMaxBytes: device.Layout.Max,
		StashOffset: android.Stash, AndroidSuper: android.Super, Partitions: map[string]int64{"up_param": device.Splash}}
	for name := range z3sGPT {
		c.Partitions[name] = device.Partitions[name]
	}
	if err := checkConfig(c); err != nil {
		t.Fatal(err)
	}
	return c
}

func TestZ3SStrictIdentityAndRecoveryLayout(t *testing.T) {
	c := z3sRestoreConfig(t)
	for _, tc := range []struct {
		model, firmware, product string
		accept                   bool
	}{
		{"SM-G988B", "G988BXXSNHYB1", "z3s", true},
		{"SM-G988B/DS", "G988BXXUEFVG5", "z3s", true},
		{"SM-G988B", "G988BXXSNHYB1", "c2s", false},
		{"SM-G988B", "G988NXXSNHYB1", "z3s", false},
		{"SM-G988N", "G988NXXSNHYB1", "z3s", false},
		{"SM-N986B", "N986BXXSIHYH3", "z3s", false},
	} {
		err := verifyIdentity(c, tc.model, tc.firmware, tc.product, "exynos990", "0", "unlocked")
		if (err == nil) != tc.accept {
			t.Errorf("%+v: %v", tc, err)
		}
	}
	for i, change := range []func(*Config){
		func(c *Config) { c.Models = append(c.Models, "SM-G988N") },
		func(c *Config) { c.Products[0] = "c2s" },
		func(c *Config) { c.Partitions["userdata"] += 1 << 30 },
		func(c *Config) { c.StashOffset -= 4096 },
		func(c *Config) { c.AndroidSuper.Groups[0].MaxSize -= 4096 },
		func(c *Config) { c.AndroidSuper.Alignment = 524288 },
		func(c *Config) { c.AndroidSuper.MetadataSlots = 1 },
	} {
		c = z3sRestoreConfig(t)
		change(&c)
		if checkConfig(c) == nil {
			t.Errorf("accepted wrong z3s configuration %d", i)
		}
	}
}

func TestZ3SLivePartitionEvidence(t *testing.T) {
	var hardware struct {
		Block  uint64                                  `json:"partition_block_bytes"`
		Ranges map[string]struct{ First, Last uint64 } `json:"partition_ranges"`
	}
	loadZ3S(t, "hardware.json", &hardware)
	if len(hardware.Ranges) != 4 {
		t.Fatal("incomplete device measurements")
	}
	c := z3sRestoreConfig(t)
	disk := t.TempDir()
	write := func(name string, value uint64) {
		t.Helper()
		if err := os.MkdirAll(filepath.Dir(name), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(name, []byte(fmt.Sprintln(value)), 0600); err != nil {
			t.Fatal(err)
		}
	}
	queue := filepath.Join(disk, "queue", "logical_block_size")
	for name, measured := range hardware.Ranges {
		path := filepath.Join(disk, name)
		start := filepath.Join(path, "start")
		size := filepath.Join(path, "size")
		capacity := uint64(c.Partitions[name])
		first := measured.First * hardware.Block / 512
		write(queue, hardware.Block)
		write(start, first)
		write(size, (measured.Last-measured.First+1)*hardware.Block/512)
		if parent, err := z3sDisk(path, name, capacity); err != nil || parent == "" {
			t.Fatalf("%s rejected: %v", name, err)
		}
		if _, err := z3sDisk(path, name, capacity+4096); err == nil {
			t.Errorf("accepted larger %s", name)
		}
		for _, bad := range []struct {
			file         string
			wrong, right uint64
		}{
			{start, first + 8, first}, {start, measured.First, first}, {size, capacity/512 - 1, capacity / 512},
			{queue, 512, hardware.Block},
		} {
			write(bad.file, bad.wrong)
			if _, err := z3sDisk(path, name, capacity); err == nil {
				t.Errorf("accepted wrong %s on %s", bad.file, name)
			}
			write(bad.file, bad.right)
		}
		if err := os.Remove(start); err != nil {
			t.Fatal(err)
		}
		if _, err := z3sDisk(path, name, capacity); err == nil {
			t.Errorf("accepted missing start for %s", name)
		}
	}
}
