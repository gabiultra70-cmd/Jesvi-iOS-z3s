#!/usr/bin/env python3
"""Exercise the actual MAX77705 negotiation code on a memory-only I2C bus."""
import argparse
import os
import platform
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
src = (root / 'xnu/files/bsd/dev/redwood_max77705.c').read_text(encoding='utf-8')
registers = '\n'.join(re.findall(r'^#define (?:CHG_ADDR|MUIC_ADDR|CHG_CNFG_0[29])\s+.*$', src, re.M))
charger = src[src.index('#define MUIC_UIC_INT'):src.index('static bool\npoll_once(')]
read = src[src.index('static bool\nchg_byte('):src.index('/* signed 16-bit current register')]
program = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "redwood_charge.h"
#define NSEC_PER_MSEC 1000000
static bool data_host;
static uint32_t bms_z3s = 1, ilim = 1, usb_ma = 1500;
static enum rw_fast_guard fast_guard;
static int32_t batt_deci = 250, chg_deci = 250, usb_deci = 250;
static int bus;
static uint8_t regs[256];
static bool redwood_usb_gadget_host(void) { return data_host; }
static void m2m_klog(char level, const char *tag, const char *fmt, ...) {
    (void)level; (void)tag; (void)fmt;
}
static void delay_for_interval(unsigned n, unsigned unit) { assert(n && unit == NSEC_PER_MSEC); }
static bool redwood_bbi2c_read_reg(int *, unsigned, unsigned, uint8_t *, unsigned);
static bool redwood_bbi2c_write_reg(int *, unsigned, unsigned, uint8_t);
static bool redwood_bbi2c_xfer(int *, unsigned, uint8_t *, unsigned, void *, unsigned);
''' + registers + '\n' + read + charger + r'''
static unsigned opcode, argument, pd_ma, pd5, requests, resets, adc, samples;
static bool pd, fail_status, fail_adc, ignored_limit, reject, pps, no_reply, unstable;
static bool reset_stuck, wrong_profile, drop_cc_once;
static unsigned input_ma(void) { return ((regs[CHG_CNFG_09] & 127) + 1) * 25; }
static unsigned charge_ma(void) { return (regs[CHG_CNFG_02] & 63) * 50; }

static bool redwood_bbi2c_write_reg(int *b, unsigned addr, unsigned reg, uint8_t v)
{
    assert(b == &bus);
    if (addr == MUIC_ADDR) {
        assert(reg == MUIC_OPCODE_END && !v);
        return true;
    }
    assert(addr == CHG_ADDR && (reg == CHG_CNFG_09 || reg == CHG_CNFG_02));
    if (drop_cc_once && reg == CHG_CNFG_02) { drop_cc_once = false; return false; }
    if (!ignored_limit) regs[reg] = v;
    return true;
}

static bool redwood_bbi2c_xfer(int *b, unsigned addr, uint8_t *w, unsigned len, void *rx, unsigned n)
{
    assert(b == &bus && addr == MUIC_ADDR && w[0] == MUIC_OPCODE_WRITE && !rx && !n);
    opcode = w[1];
    if (opcode == OP_CURRENT_SRCCAP) { assert(pd && len == 2); return true; }
    assert(len == 3 && opcode == (pd ? OP_SRCCAP_REQUEST : OP_AFC));
    argument = w[2];
    if (argument == (pd ? 2 : 0x46)) {
        assert(input_ma() <= 500 && charge_ma() <= 500 && !data_host);
        ++requests;
        if (!reject) adc = 6;
    } else {
        assert(argument == (pd ? 1 : 8));
        ++resets;
        if (!reset_stuck) adc = 2;
    }
    return true;
}

static bool redwood_bbi2c_read_reg(int *b, unsigned addr, unsigned reg, uint8_t *v, unsigned len)
{
    assert(b == &bus);
    memset(v, 0, len);
    if (addr == CHG_ADDR) {
        assert(len == 1 && (reg == CHG_CNFG_02 || reg == CHG_CNFG_09));
        v[0] = regs[reg];
        return true;
    }
    assert(addr == MUIC_ADDR);
    switch (reg) {
    case MUIC_PD_STATUS1: v[0] = pd ? PD_PSRDY : 0; return !fail_status;
    case MUIC_UIC_INT: v[0] = no_reply ? 0 : UIC_INT_APCMDRES; return true;
    case MUIC_USBC_STATUS1:
        samples++;
        v[0] = (uint8_t)((unstable && samples % 2 == 0 ? 2 : adc) << 4);
        return !fail_adc;
    case MUIC_OPCODE_READ:
        v[0] = opcode;
        if (opcode == OP_CURRENT_SRCCAP) {
            assert(len == 30);
            v[1] = ((wrong_profile ? 2 : 1) << 3) | 2;
            uint32_t pdo[2] = {(100u << 10) | (pd5 / 10),
                (180u << 10) | (pd_ma / 10) | (pps ? 3u << 30 : 0)};
            memcpy(v + 2, pdo, sizeof(pdo));
        } else {
            assert(len == (pd ? 2u : 11u));
            v[1] = reject;
        }
        return true;
    default: assert(0); return false;
    }
}

static void unplug(void)
{
    charger_limits(false, 2500, 0, false, 0);
    assert(!plugged_polls && hv_state == HV_IDLE && !pd9_ma && !pd5_ma);
    assert(input_ma() == 900 && charge_ma() == 900);
    requests = resets = samples = 0;
    adc = 2;
    reset_stuck = wrong_profile = false;
    data_host = fail_adc = fail_status = ignored_limit = reject = pps = no_reply = unstable = false;
    pd = true;
    pd_ma = 3000;
    pd5 = 1500;
    fast_guard = RW_FAST_OK;
    batt_deci = chg_deci = usb_deci = 250;
}

static void poll(int bc, int battery, int charger, int port, bool charging)
{
    batt_deci = battery;
    chg_deci = charger;
    usb_deci = port;
    fast_guard = rw_fast_guard_next(fast_guard, battery, charger, port);
    charger_limits(true, battery == INT32_MIN ? 2500 : battery * 10, bc, charging, adc == 6 ? 9000 : 5000);
}

static void normal(void) { poll(0x83, 250, 250, 250, true); }
static void connect(void)
{
    normal();
    normal();
    assert(requests == 0);
    normal();
    if (hv_state == HV_ACTIVE) {
        assert(input_ma() <= 500 && charge_ma() <= 500);
        normal(); /* New fuel gauge sample independent of the voltage request. */
    }
}

int main(void)
{
    const uint16_t *tables[] = {rw_z3s_batt_adc, rw_z3s_chg_adc, rw_z3s_usb_adc};
    for (unsigned t = 0; t < 3; t++) {
        assert(rw_adc_to_deci(-1, tables[t]) == INT32_MIN);
        for (int i = 0; i < 23; ++i) assert(rw_adc_to_deci(tables[t][i], tables[t]) == 900 - 50 * i);
        for (int raw = 1; raw < 4096; ++raw)
            assert(rw_adc_to_deci(raw, tables[t]) <= rw_adc_to_deci(raw - 1, tables[t]));
    }
    assert(rw_fast_guard_next(RW_FAST_OK, 149, 250, 250) == RW_FAST_THERMAL);
    assert(rw_fast_guard_next(RW_FAST_OK, -200, 250, 250) == RW_FAST_SENSOR);
    assert(rw_fast_guard_next(RW_FAST_OK, 150, 599, 599) == RW_FAST_OK);
    assert(rw_fast_guard_next(RW_FAST_OK, 400, 250, 250) == RW_FAST_THERMAL);
    assert(rw_fast_guard_next(RW_FAST_THERMAL, 379, 579, 579) == RW_FAST_OK);
    assert(rw_fast_guard_next(RW_FAST_THERMAL, 380, 250, 250) == RW_FAST_THERMAL);
    assert(rw_fast_guard_next(RW_FAST_THERMAL, 169, 250, 250) == RW_FAST_THERMAL);
    assert(rw_fast_guard_next(RW_FAST_OK, 250, INT32_MIN, 250) == RW_FAST_SENSOR);
    assert(rw_fast_guard_next(RW_FAST_OK, 250, 250, INT32_MIN) == RW_FAST_SENSOR);
    assert(!rw_fast_wall(false, false, 3, 5, RW_FAST_OK));
    assert(!rw_fast_wall(true, false, 1, 5, RW_FAST_OK));
    assert(rw_charge_status(true,false,true,false,false,RW_FAST_OK,false,true,true,9050,1200) == RW_CHARGE_PD9);
    assert(rw_charge_status(true,false,true,false,false,RW_FAST_OK,false,true,false,9010,900) == RW_CHARGE_AFC9);
    assert(rw_charge_status(true,false,true,false,false,RW_FAST_OK,false,true,true,5100,900) == RW_CHARGE_WIRED);
    assert(rw_charge_status(true,false,true,false,false,RW_FAST_OK,false,true,true,9000,0) == RW_CHARGE_WIRED);
    assert(rw_charge_status(true,false,true,false,false,RW_FAST_THERMAL,false,false,false,5000,700) == RW_CHARGE_WIRED);
    assert(rw_charge_status(true,false,false,false,false,RW_FAST_THERMAL,false,false,false,5000,0) == RW_CHARGE_THERMAL);
    assert(rw_charge_status(false,true,true,false,false,RW_FAST_OK,false,false,false,9000,0) == RW_CHARGE_WIRELESS);
    puts("PASS: z3s ADC calibration, thermal hysteresis and measured fast-charge indication");

    regs[CHG_CNFG_02] = 0x52; regs[CHG_CNFG_09] = 0x23;
    hv_on = 1;
    unplug(); connect();
    assert(requests == 1 && samples >= 2 && hv_state == HV_ACTIVE && hv_pd);
    assert(input_ma() == 1650 && charge_ma() == 2500 && pd5_ma == 0);
    poll(0x83, 400, 250, 250, true);
    assert(resets == 1 && hv_state == HV_COOLING && input_ma() <= 900 && charge_ma() <= 900);
    poll(0x83, 390, 250, 250, true);
    assert(requests == 1 && hv_state == HV_COOLING);
    normal();
    assert(requests == 2 && hv_state == HV_ACTIVE);
    poll(0x83, 250, 250, 600, true);
    assert(resets == 2 && hv_state == HV_COOLING);
    unplug(); pd = false; connect();
    assert(requests == 1 && hv_state == HV_ACTIVE && !hv_pd && input_ma() == 1650);
    poll(0x83, 250, 600, 250, true);
    assert(resets == 1 && hv_state == HV_COOLING);
    unplug(); pd_ma = 1510; connect();
    assert(input_ma() == 1500);
    unplug(); pps = true; connect();
    assert(!requests && hv_state == HV_FAILED);
    unplug(); pd_ma = 1490; pd5 = 500; connect();
    assert(!requests && input_ma() <= 500);
    unplug(); data_host = true; connect();
    assert(!requests && hv_state == HV_FAILED && input_ma() <= usb_ma);
    unplug(); fail_status = true; connect(); normal();
    assert(!requests && hv_state == HV_FAULT && input_ma() <= 500);
    unplug(); reject = true; connect();
    assert(requests == 1 && resets == 1 && hv_state == HV_FAULT && input_ma() <= 900);
    normal(); assert(requests == 1);
    unplug(); no_reply = true; connect(); normal();
    assert(requests == 0 && hv_state == HV_FAULT && input_ma() <= 500);
    unplug(); unstable = true; connect();
    assert(requests == 1 && resets == 1 && hv_state == HV_FAULT);
    unplug(); connect(); adc = 8; normal();
    assert(hv_state == HV_FAULT && resets == 1);
    unplug(); connect(); fail_adc = true; normal();
    assert(hv_state == HV_FAULT && resets == 1);
    unplug(); connect(); poll(0x83, INT32_MIN, 250, 250, true);
    assert(resets == 1 && hv_state == HV_COOLING && charge_ma() <= 900);
    unplug(); connect(); poll(-1, 250, 250, 250, true);
    assert(resets == 1 && hv_state == HV_FAULT);
    unplug(); connect(); poll(0x83, 510, 250, 250, true);
    assert(hv_state == HV_COOLING && charge_ma() == 100);
    unplug();
    for (unsigned i = 0; i < 8; ++i) poll(0x83, 250, 250, 250, false);
    assert(!requests);
    unplug(); connect(); reset_stuck = true;
    poll(0x83, 400, 250, 250, true);
    assert(hv_state == HV_FAULT && resets == 1 && adc == 6);
    normal(); normal();
    assert(requests == 1 && input_ma() <= 500 && charge_ma() <= 500);
    unplug(); connect(); charger_limits(false, 2500, 0x83, false, 9000);
    assert(hv_state == HV_FAULT && resets == 1 && input_ma() <= 500);
    unplug(); connect(); poll(-1, 520, 250, 250, true);
    assert(hv_state == HV_FAULT && input_ma() <= 500 && charge_ma() == 100);
    unplug(); wrong_profile = true; connect(); normal();
    assert(!requests && hv_state == HV_FAULT && input_ma() <= 500);
    unplug(); adc = 7; connect();
    assert(!requests && hv_state == HV_FAULT && input_ma() <= 500);
    unplug(); normal(); normal();
    charger_limits(true, 2500, 0x83, true, 9100);
    assert(!requests && hv_state == HV_FAULT && input_ma() <= 500);
    unplug(); normal(); normal(); normal();
    assert(requests == 1 && adc == 6 && input_ma() <= 500);
    charger_limits(true, 2500, 0x83, true, 5200);
    assert(hv_state == HV_FAULT && resets == 1 && input_ma() <= 500);
    unplug(); connect();
    charger_limits(true, 2500, 0x83, true, 10500);
    assert(hv_state == HV_FAULT && resets == 1 && input_ma() <= 500);
    /* A second guarded poll must not put back the 900 mA boot limits. */
    for (unsigned fault = 0; fault < 4; ++fault) {
        unplug(); connect();
        for (unsigned i = 0; i < 5; ++i) {
            poll(0x83, fault == 0 ? 410 : 250, fault == 1 ? INT32_MIN : 250,
                 fault == 2 ? 600 : 250, fault != 3);
            assert(hv_state == HV_COOLING && resets == 1 && requests == 1);
            if (fault == 0) assert(input_ma() <= 900 && charge_ma() <= 900);
            else assert(input_ma() <= 500 && charge_ma() <= 500);
        }
    }
    /* A hot battery stops 9 V but keeps a verified 5 V fallback at 900 mA. */
    unplug();
    for (unsigned i = 0; i < 5; ++i) poll(0x83, 400, 250, 250, true);
    assert(!requests && hv_state == HV_IDLE && input_ma() == 900 && charge_ma() == 900);
    /* A hot USB connector further reduces fallback to 500 mA. */
    unplug();
    for (unsigned i = 0; i < 5; ++i) poll(0x83, 400, 250, 600, true);
    assert(!requests && hv_state == HV_IDLE && input_ma() == 500 && charge_ma() == 500);
    /* At the battery's 50 C stop, the charger gets only its 100 mA floor. */
    unplug();
    for (unsigned i = 0; i < 5; ++i) poll(0x83, 500, 250, 250, true);
    assert(!requests && hv_state == HV_IDLE && input_ma() <= 500 && charge_ma() == 100);
    unplug(); usb_ma = 100; data_host = true; connect();
    poll(0x83, 250, 250, 600, true);
    assert(input_ma() == 100 && charge_ma() <= 500);
    usb_ma = 1500;
    for (unsigned fault = 0; fault < 3; ++fault) {
        unplug(); pps = true; pd5 = 3000; connect();
        assert(hv_state == HV_FAILED && input_ma() == 3000 && !requests);
        if (fault == 0) fail_adc = true;
        if (fault == 1) adc = 6;
        charger_limits(true, 2500, 0x83, true, fault == 2 ? 9500 : 5000);
        fail_adc = false; adc = 2;
        for (unsigned i = 0; i < 4; ++i) {
            assert(hv_state == HV_FAULT && !requests && input_ma() <= 500 && charge_ma() <= 500);
            normal();
        }
    }
    unplug(); connect(); adc = 2; normal(); normal();
    assert(hv_state == HV_FAULT && input_ma() <= 500 && charge_ma() <= 500);
    for (unsigned missing = 0; missing < 2; ++missing) {
        unplug(); pps = true; pd5 = 3000; connect();
        charger_limits(false, 2500, missing ? -1 : 0x83, false, 5000);
        assert(hv_state == HV_FAULT && input_ma() <= 500 && charge_ma() <= 500);
        normal();
        assert(!requests && !pd5_ma && input_ma() <= 500 && charge_ma() <= 500);
    }
    unplug(); connect(); poll(0x81, 250, 250, 250, true);
    assert(resets == 1 && input_ma() <= 500 && charge_ma() <= 500);
    /* A limit of zero is a register code here, not a request for the default.
     * Exhaust all current fields and ensure that unrelated bits survive. */
    unplug();
    for (unsigned in = 0; in < 128; ++in) for (unsigned cc = 0; cc < 64; ++cc) {
        uint8_t c2 = (uint8_t)(0xc0 | cc), c9 = (uint8_t)(0x80 | in);
        uint8_t want2 = 63, want9 = 127;
        charger_lower_limits(c2, c9, &want2, &want9);
        assert((want2 & 0x3f) == (cc < 10 ? cc : 10) && (want2 & 0xc0) == 0xc0);
        assert((want9 & 0x7f) == (in < 19 ? in : 19) && (want9 & 0x80) == 0x80);
        want2 = 2; want9 = 3;
        charger_lower_limits(c2, c9, &want2, &want9);
        assert((want2 & 0x3f) == (cc < 2 ? cc : 2) && (want9 & 0x7f) == (in < 3 ? in : 3));
    }
    /* A partially accepted increase must roll back both fields. */
    unplug(); normal(); normal(); normal(); drop_cc_once = true; normal();
    assert(!drop_cc_once && !ilim && !hv_on && hv_state == HV_FAULT && resets == 1);
    assert(input_ma() <= 500 && charge_ma() <= 500);
    ilim = hv_on = 1; /* Simulate a fresh driver instance for the separate readback test. */
    unplug(); ignored_limit = true; connect();
    assert(!ilim && !hv_on && !requests);
    puts("PASS: persistent faults, 5 V voltage disagreement, partial writes and 8192 limit pairs");
    puts("PASS: MAX77705 negotiation and fallback on a memory-only bus (PD, AFC, hosts, faults, thermal limits)");
}
'''
args = argparse.ArgumentParser(description=__doc__)
args.add_argument('--linux-checks', action='store_true',
                  help='Repeat with Clang sanitizers and ARM64 GCC, using QEMU only on non-ARM hosts')
args.add_argument('--ios-test', type=Path, help='Also build the memory-only test for ARM64 with the iPhone SDK')
options = args.parse_args()
with tempfile.TemporaryDirectory() as work:
    cfile = Path(work) / 'charging.c'
    exe = Path(work) / ('charging.exe' if os.name == 'nt' else 'charging')
    cfile.write_text(program, encoding='utf-8')
    common = ['-std=c11', '-Wall', '-Wextra', '-Werror', '-UNDEBUG',
              '-iquote', str(root / 'xnu/files/bsd/sys'), str(cfile)]
    subprocess.run([shutil.which('cc') or 'cc', *common, '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
    if options.linux_checks:
        sanitized = Path(work) / 'charging-sanitized'
        arm = Path(work) / 'charging-arm64'
        subprocess.run(['clang', '-O1', '-g', '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                        *common, '-o', str(sanitized)], check=True)
        subprocess.run([str(sanitized)], check=True)
        native = platform.machine().lower() in ('arm64', 'aarch64')
        compiler = ['gcc'] if native else ['aarch64-linux-gnu-gcc', '-static']
        runner = [] if native else ['qemu-aarch64']
        subprocess.run([*compiler, '-O2', *common, '-o', str(arm)], check=True)
        subprocess.run([*runner, str(arm)], check=True)
        print('PASS: charger bus tests on host, ASan/UBSan and', 'native' if native else 'emulated', 'ARM64')
    if options.ios_test:
        subprocess.run(['xcrun', '--sdk', 'iphoneos', 'clang', '-target', 'arm64-apple-ios16.5',
                        '-O1', *common, '-o', str(options.ios_test)], check=True)
