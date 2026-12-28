// SPDX-License-Identifier: MIT
package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
)

// Measured GPT entries on the 128 GB SM-G988B. These are comparison values
// only. The installer continues to open named partitions, never raw offsets.
const z3sBlock = 4096

type z3sRange struct{ first, last uint64 }

var z3sGPT = map[string]z3sRange{
	"boot":     {31120, 46223},
	"recovery": {46224, 63071},
	"super":    {103424, 2407423},
	"userdata": {2850304, 31232511},
}

func (r z3sRange) bytes() uint64 { return (r.last - r.first + 1) * z3sBlock }

func checkZ3SConfig(c Config) error {
	if len(c.Models) != 1 || c.Models[0] != "SM-G988B" || len(c.Products) != 1 || c.Products[0] != "z3s" {
		return errors.New("expected the z3s SM-G988B installer profile")
	}
	for name, r := range z3sGPT {
		if c.Partitions[name] != int64(r.bytes()) {
			return fmt.Errorf("z3s %s size differs from the 128 GB layout", name)
		}
	}
	// The splash is optional. Its capacity must also be checked live.
	if n, ok := c.Partitions["up_param"]; ok && n != 8<<20 {
		return errors.New("unexpected z3s splash size")
	}
	a := c.AndroidSuper
	if a.MetadataMaxSize != 65536 || a.MetadataSlots != 2 || a.LogicalBlockSize != z3sBlock ||
		a.Alignment != 1<<20 || a.FirstLogicalSector != 2048 || len(a.Groups) != 1 ||
		a.Groups[0] != (AndroidGroup{"group_basic", 9432989696}) ||
		c.StashOffset != c.Partitions["super"]-(2<<20) {
		return errors.New("unexpected z3s Android super geometry or map backup offset")
	}
	return nil
}

// The ROMs use different amounts of space for Android. Compare geometry,
// never a ROM's exact extents. A saved map must not occupy its own backup.
func checkZ3SMap(m *lpMetadata, c Config) error {
	want := c.AndroidSuper.metadata(c.Partitions["super"])
	if m.MaxSize != want.MaxSize || m.Slots != want.Slots || m.BlockSize != want.BlockSize ||
		!slices.Equal(m.Devices, want.Devices) || !slices.Equal(m.Groups, want.Groups) {
		return errors.New("Android map does not match z3s super geometry")
	}
	last := uint64(c.StashOffset / lpSector)
	for _, x := range m.Extents {
		// Linear extents use sectors on super. Zero extents occupy no space.
		if x.Type == 1 {
			continue
		}
		if x.Type != 0 || x.Source != 0 || x.Data < want.Devices[0].FirstSector ||
			x.Data >= last || x.Sectors == 0 || x.Sectors > last-x.Data {
			return errors.New("Android extent outside the z3s data area or overlapping map backup")
		}
	}
	return nil
}

// Equal names and lengths do not prove that these are the empty volumes
// written by Restore. Also check sector placement, attributes and groups.
func checkZ3SRestored(m *lpMetadata, c Config) error {
	if err := checkZ3SMap(m, c); err != nil {
		return err
	}
	if len(m.Partitions) == 0 && len(m.Extents) == 0 {
		return nil
	}
	want := m.emptied().withPlaceholders()
	if !slices.Equal(m.Partitions, want.Partitions) || !slices.Equal(m.Extents, want.Extents) {
		return errors.New("z3s super does not match the empty Restore placeholders")
	}
	return nil
}

// Linux exposes partition start and size in 512-byte sectors even on
// 4 KiB logical devices. Resolve the symlink before walking to the parent
// disk so that the queue is read from the actual device.
func z3sDisk(sys, name string, capacity uint64) (string, error) {
	r, ok := z3sGPT[name]
	if !ok {
		if name == "up_param" && capacity == 8<<20 {
			return "", nil
		}
		return "", fmt.Errorf("unexpected z3s partition or size for %s", name)
	}
	part, err := filepath.EvalSymlinks(sys)
	if err != nil {
		return "", err
	}
	disk := filepath.Dir(part)
	for _, field := range []struct {
		path string
		want uint64
	}{
		{filepath.Join(disk, "queue", "logical_block_size"), z3sBlock},
		{filepath.Join(part, "start"), r.first * (z3sBlock / 512)},
		{filepath.Join(part, "size"), r.bytes() / 512},
	} {
		raw, e := os.ReadFile(field.path)
		if e != nil {
			return "", fmt.Errorf("read z3s %s layout: %w", name, e)
		}
		n, e := strconv.ParseUint(strings.TrimSpace(string(raw)), 10, 64)
		if e != nil || n != field.want {
			return "", fmt.Errorf("z3s %s %s differs from the 128 GB layout", name, filepath.Base(field.path))
		}
	}
	if capacity != r.bytes() {
		return "", fmt.Errorf("z3s %s capacity differs from the 128 GB layout", name)
	}
	return disk, nil
}
