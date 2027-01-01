# Sourced from userland/build.sh after changing into userland/.
# Preserve explicit overrides. Unprofiled builds in this S20 checkout follow
# its tracked boot line; an explicit other DEVICE keeps its existing behavior.
if [ -z "${SOFTWARE_PASSCODE+x}" ]; then
	SOFTWARE_PASSCODE=0
	case "${JESVI_TARGET:-${DEVICE:-x1slte}}" in
		x1slte) passcode_line=../devices/exynos990/x1slte/x1slte.cmdline ;;
		z3s)    passcode_line=../devices/exynos990/z3s/z3s.cmdline ;;
		*)      passcode_line= ;;
	esac
	if [ -n "$passcode_line" ] &&
	    grep -Eq '(^|[[:space:]])softpasscode=1([[:space:]]|$)' "$passcode_line"; then
		SOFTWARE_PASSCODE=1
	fi
fi
case "$SOFTWARE_PASSCODE" in
0|1) ;;
*) echo 'build.sh: SOFTWARE_PASSCODE must be 0 or 1' >&2; exit 1 ;;
esac
