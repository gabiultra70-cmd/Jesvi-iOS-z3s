/* Apply the saved z3s panel mode after launchd starts the display stack.
 * 60 Hz is the native fallback. 120 Hz uses the kernel's validated 1080p mode. */
#import <Foundation/Foundation.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>

static bool
has_boot_arg(const char *wanted)
{
	char args[2048] = {0};
	size_t size = sizeof(args) - 1;
	size_t length = strlen(wanted);

	if (sysctlbyname("kern.bootargs", args, &size, NULL, 0) != 0) {
		return false;
	}
	args[size < sizeof(args) ? size : sizeof(args) - 1] = 0;
	for (char *p = args; *p != 0;) {
		while (*p == ' ') {
			p++;
		}
		char *end = strchr(p, ' ');
		size_t word = end != NULL ? (size_t)(end - p) : strlen(p);
		if (word == length && strncmp(p, wanted, length) == 0) {
			return true;
		}
		p = end != NULL ? end + 1 : p + word;
	}
	return false;
}

static bool
use_120_hz(void)
{
	static const char path[] = "/var/mobile/Library/Preferences/com.redwood.displayrefresh.plist";
	int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
	struct stat st;
	NSMutableData *data;
	bool result = false;

	if (fd < 0 || fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || (st.st_uid != 501 && st.st_uid != 0) ||
	    (st.st_mode & 0022) != 0 || st.st_size <= 0 || st.st_size > 4096) {
		if (fd >= 0) {
			close(fd);
		}
		return false;
	}
	data = [NSMutableData dataWithLength:(NSUInteger)st.st_size];
	ssize_t n = read(fd, data.mutableBytes, data.length);
	close(fd);
	if (n != (ssize_t)data.length) {
		return false;
	}
	id object = [NSPropertyListSerialization propertyListWithData:data options:NSPropertyListImmutable format:NULL error:NULL];
	if ([object isKindOfClass:NSDictionary.class] && [object[@"Use120Hz"] isKindOfClass:NSNumber.class]) {
		result = [object[@"Use120Hz"] boolValue];
	}
	return result;
}

int
main(void)
{
	static const char command[] = "fb.mode 1 1 1";

	if (!has_boot_arg("bms_z3s=1")) {
		return 0;
	}
	if (!use_120_hz()) {
		printf("display-refresh: using native 1440x3200 at 60 Hz\n");
		return 0;
	}
	/* The framebuffer refuses a live mode change while the display is off or before its
	 * presenter is running. Those are safe to retry; a hardware validation/write failure
	 * is not, so stop on any other response and retain the driver's safety gate. */
	for (unsigned attempt = 0; attempt < 24; attempt++) {
		char answer[4096] = {0};
		size_t size = sizeof(answer) - 1;
		if (sysctlbyname("kern.redwood.poke", answer, &size, (void *)command, sizeof(command) - 1) == 0) {
			answer[size < sizeof(answer) ? size : sizeof(answer) - 1] = 0;
			printf("display-refresh: %s", answer);
			if (strstr(answer, "switched (see the fb_mode lines") != NULL ||
			    strstr(answer, "resolution already switched") != NULL) {
				return 0;
			}
			if (strstr(answer, "the display is off") == NULL && strstr(answer, "presenter did not answer") == NULL &&
			    strstr(answer, "no framebuffer") == NULL) {
				return 1;
		}
		} else {
			perror("display-refresh: kern.redwood.poke");
		}
		sleep(3);
	}
	fprintf(stderr, "display-refresh: 120 Hz was selected, but the live framebuffer switch never became available; "
	    "the native 60 Hz mode was retained\n");
	return 1;
}
