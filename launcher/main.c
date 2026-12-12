#include <ctype.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "xsdk/kernel.h"
#include "xsdk/log.h"
#include "xsdk/thread.h"
#include "xsdk/xam.h"

enum {
	LAUNCH_DATA_BYTES = 1020,
	LAUNCH_HIDE_SIGNOUT_OFFSET = 0x010, // read by the sign-out gate in tools/patch_xefu.py
	LAUNCH_XEFU_PATH_OFFSET = 0x018, // XeFu path read by the patched xbox.xex
	LAUNCH_XEFU_PATH_BYTES = 0x28,
	LAUNCH_X_OFFSET = 0x040,
	LAUNCH_Y_OFFSET = 0x0D0,
	LAUNCH_CACHE_OFFSET = 0x160,
	LAUNCH_PATH_SLOT_BYTES = 0x90,
	XBE_PATH_OFFSET = 508, // 0x1FC
	XBE_PATH_MAX_BYTES = LAUNCH_DATA_BYTES - XBE_PATH_OFFSET,
	PATH_BUF_BYTES = 512,
};

typedef NTSTATUS (*XamLoaderLaunchTitleExFn)(
	const char *launch_path, const char *mount_path, const char *cmd_line, uint32_t flags);

typedef struct {
	char xefu[128];
	char xefutitle[128];
	char xbe[128];
	char launch_mode[32];
	uint32_t show_logo;
	uint32_t hide_signout;
	uint32_t region_flags;
} Config;

static ANSI_STRING make_ansi(const char *text)
{
	const size_t len = strlen(text);
	return (ANSI_STRING){ .length = (uint16_t)len, .maximum_length = (uint16_t)(len + 1), .pointer = text };
}

static bool file_exists(const char *path)
{
	struct stat st;
	return stat(path, &st) == 0 && !S_ISDIR(st.st_mode);
}

static bool ensure_dir(const char *path)
{
	if (mkdir(path, 0777) == 0 || errno == EEXIST)
		return true;
	xsdk_log_write("xefu_usb: mkdir(%s) failed: errno=%d", path, errno);
	return false;
}

static void trim_inplace(char *s)
{
	char *p = s;
	while (*p && isspace((unsigned char)*p))
		p++;
	if (p != s)
		memmove(s, p, strlen(p) + 1);
	size_t n = strlen(s);
	while (n > 0 && isspace((unsigned char)s[n - 1]))
		s[--n] = '\0';
}

static void load_config(Config *cfg)
{
	memset(cfg, 0, sizeof(*cfg));
	if (file_exists("game:/hddx/Compatibility/config_loader_xefu7.xex"))
		snprintf(cfg->xefu, sizeof(cfg->xefu), "config_loader_xefu7.xex");
	else
		snprintf(cfg->xefu, sizeof(cfg->xefu), "xefu7.xex");
	snprintf(cfg->xbe, sizeof(cfg->xbe), "default.xbe");
	cfg->show_logo = 1;
	cfg->hide_signout = 1;

	FILE *f = fopen("game:/xefu_usb.ini", "r");
	if (!f)
		return;

	char line[256];
	while (fgets(line, sizeof(line), f)) {
		trim_inplace(line);
		if (!line[0] || line[0] == '#' || line[0] == ';')
			continue;
		char *eq = strchr(line, '=');
		if (!eq)
			continue;
		*eq = '\0';
		char *key = line;
		char *val = eq + 1;
		trim_inplace(key);
		trim_inplace(val);
		if (!val[0])
			continue;

		if (strcmp(key, "xefu") == 0)
			snprintf(cfg->xefu, sizeof(cfg->xefu), "%s", val);
		else if (strcmp(key, "xefutitle") == 0)
			snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "%s", val);
		else if (strcmp(key, "xbe") == 0)
			snprintf(cfg->xbe, sizeof(cfg->xbe), "%s", val);
		else if (strcmp(key, "launch_mode") == 0)
			snprintf(cfg->launch_mode, sizeof(cfg->launch_mode), "%s", val);
		else if (strcmp(key, "show_logo") == 0)
			cfg->show_logo = (uint32_t)strtoul(val, NULL, 0);
		else if (strcmp(key, "hide_signout") == 0)
			cfg->hide_signout = (uint32_t)strtoul(val, NULL, 0);
		else if (strcmp(key, "region_flags") == 0)
			cfg->region_flags = (uint32_t)strtoul(val, NULL, 0);
	}
	fclose(f);
}

static bool equals_ignore_case(const char *a, const char *b)
{
	while (*a && *b) {
		if (tolower((unsigned char)*a) != tolower((unsigned char)*b))
			return false;
		a++;
		b++;
	}
	return *a == '\0' && *b == '\0';
}

static void resolve_xefutitle(Config *cfg)
{
	if (equals_ignore_case(cfg->xefutitle, "none")) {
		cfg->xefutitle[0] = '\0';
		return;
	}
	if (cfg->xefutitle[0])
		return;
	if (equals_ignore_case(cfg->xefu, "xefu.xex") ||
		equals_ignore_case(cfg->xefu, "xefu1_1.xex") ||
		equals_ignore_case(cfg->xefu, "xefu2.xex") ||
		equals_ignore_case(cfg->xefu, "xefu3.xex")) {
		cfg->xefutitle[0] = '\0';
	} else if (strstr(cfg->xefu, "xefu5") != NULL) {
		snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "xefutitle5.xex");
	} else if (strstr(cfg->xefu, "xefu6") != NULL) {
		snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "xefutitle6.xex");
	} else if (strstr(cfg->xefu, "7b") != NULL) {
		snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "xefutitle7b.xex");
	} else if (strstr(cfg->xefu, "2019") != NULL || strstr(cfg->xefu, "2021") != NULL) {
		snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "xefutitle.xex");
	} else {
		snprintf(cfg->xefutitle, sizeof(cfg->xefutitle), "xefutitle7.xex");
	}
}

static bool extract_base_dir(char *out, size_t out_sz)
{
	if (!ExLoadedImageName || !ExLoadedImageName[0]) {
		xsdk_log_write("xefu_usb: ExLoadedImageName is empty");
		return false;
	}
	const char *last_slash = strrchr(ExLoadedImageName, '\\');
	if (!last_slash || last_slash == ExLoadedImageName) {
		xsdk_log_write("xefu_usb: unexpected ExLoadedImageName: %s", ExLoadedImageName);
		return false;
	}
	const size_t dir_len = (size_t)(last_slash - ExLoadedImageName);
	if (dir_len >= out_sz) {
		xsdk_log_write("xefu_usb: base_dir too long (%u bytes)", (unsigned)dir_len);
		return false;
	}
	memcpy(out, ExLoadedImageName, dir_len);
	out[dir_len] = '\0';
	return true;
}

static bool relink(const char *link_name, const char *target_path)
{
	const ANSI_STRING link = make_ansi(link_name);
	const ANSI_STRING target = make_ansi(target_path);
	const NTSTATUS del_st = ObDeleteSymbolicLink(&link);
	const NTSTATUS crt_st = ObCreateSymbolicLink(&link, &target);
	xsdk_log_write("xefu_usb: relink %s -> %s (del=0x%08X, create=0x%08X)",
		link_name, target_path, (unsigned)del_st, (unsigned)crt_st);
	return NT_SUCCESS(crt_st);
}

static void write_be32(uint8_t *dst, uint32_t val)
{
	dst[0] = (uint8_t)(val >> 24);
	dst[1] = (uint8_t)(val >> 16);
	dst[2] = (uint8_t)(val >> 8);
	dst[3] = (uint8_t)val;
}

int main(void)
{
	xsdk_log_write("xefu_usb: starting build=4 (image=%s)", ExLoadedImageName ? ExLoadedImageName : "<null>");

	char base_dir[PATH_BUF_BYTES];
	if (!extract_base_dir(base_dir, sizeof(base_dir)))
		return 1;

	Config cfg;
	load_config(&cfg);
	resolve_xefutitle(&cfg);
	xsdk_log_write("xefu_usb: config xefu=%s xefutitle=%s xbe=%s show_logo=%u hide_signout=%u region_flags=0x%08X",
		cfg.xefu, cfg.xefutitle[0] ? cfg.xefutitle : "<none>", cfg.xbe, (unsigned)cfg.show_logo,
		(unsigned)cfg.hide_signout, (unsigned)cfg.region_flags);

	// Ensure writable save & cache directories exist on the USB/base folder.
	ensure_dir("game:/xbox1");
	ensure_dir("game:/xbox1/TDATA");
	ensure_dir("game:/xbox1/UDATA");
	ensure_dir("game:/cache");
	ensure_dir("game:/cache/Xbox0");
	ensure_dir("game:/cache/Xbox1");
	ensure_dir("game:/cache/Xbox2");

	char check_path[PATH_BUF_BYTES];
	snprintf(check_path, sizeof(check_path), "game:/hddx/Compatibility/%s", cfg.xefu);
	if (!file_exists(check_path)) {
		xsdk_log_write("xefu_usb: missing %s", check_path);
		return 1;
	}
	if (cfg.xefutitle[0]) {
		snprintf(check_path, sizeof(check_path), "game:/hddx/Compatibility/%s", cfg.xefutitle);
		if (!file_exists(check_path)) {
			xsdk_log_write("xefu_usb: missing %s", check_path);
			return 1;
		}
	}
	snprintf(check_path, sizeof(check_path), "game:/game/%s", cfg.xbe);
	if (!file_exists(check_path)) {
		xsdk_log_write("xefu_usb: missing %s", check_path);
		return 1;
	}

	char target_x[PATH_BUF_BYTES];
	char target_cache[PATH_BUF_BYTES];
	char game_mount[PATH_BUF_BYTES];
	char xbe_device_path[PATH_BUF_BYTES];
	char xefu_launch_path[256];

	if (snprintf(target_x, sizeof(target_x), "%s\\hddx\\Compatibility", base_dir) >= (int)sizeof(target_x) ||
		snprintf(target_cache, sizeof(target_cache), "%s\\cache", base_dir) >= (int)sizeof(target_cache) ||
		snprintf(game_mount, sizeof(game_mount), "%s\\game", base_dir) >= (int)sizeof(game_mount) ||
		snprintf(xbe_device_path, sizeof(xbe_device_path), "%s\\game\\%s", base_dir, cfg.xbe) >=
			(int)sizeof(xbe_device_path) ||
		snprintf(xefu_launch_path, sizeof(xefu_launch_path), "X:\\%s", cfg.xefu) >= (int)sizeof(xefu_launch_path)) {
		xsdk_log_write("xefu_usb: constructed path overflow");
		return 1;
	}

	if (!relink("\\??\\X:", target_x) ||
		!relink("\\??\\Y:", base_dir) ||
		!relink("\\??\\cache:", target_cache)) {
		xsdk_log_write("xefu_usb: failed creating one or more symbolic links");
		return 1;
	}

	const size_t x_len = strlen(target_x);
	const size_t y_len = strlen(base_dir);
	const size_t cache_len = strlen(target_cache);
	const size_t xbe_len = strlen(xbe_device_path);
	if (x_len + 1 > LAUNCH_PATH_SLOT_BYTES ||
		y_len + 1 > LAUNCH_PATH_SLOT_BYTES ||
		cache_len + 1 > LAUNCH_PATH_SLOT_BYTES) {
		xsdk_log_write("xefu_usb: USB symlink path exceeds %u bytes", (unsigned)LAUNCH_PATH_SLOT_BYTES);
		return 1;
	}
	if (xbe_len + 1 > XBE_PATH_MAX_BYTES) {
		xsdk_log_write("xefu_usb: XBE path exceeds 511 bytes (%u)", (unsigned)xbe_len);
		return 1;
	}

	// With the logo, the patched xbox.xex runs first, draws it and launches the XeFu stored in LaunchData.
	bool use_logo = cfg.show_logo != 0;
	if (use_logo && !file_exists("game:/hddx/Compatibility/xbox_logo.xex")) {
		xsdk_log_write("xefu_usb: xbox_logo.xex not found, starting without logo");
		use_logo = false;
	}
	if (use_logo && strlen(xefu_launch_path) + 1 > LAUNCH_XEFU_PATH_BYTES) {
		xsdk_log_write("xefu_usb: XeFu file name too long for the logo stage, starting without logo");
		use_logo = false;
	}

	uint8_t launch_data[LAUNCH_DATA_BYTES];
	memset(launch_data, 0, sizeof(launch_data));
	write_be32(launch_data + 0x00, use_logo ? 0U : 1U); // 0 = boot request for xbox.xex, 1 = ready for XeFu
	write_be32(launch_data + 0x08, cfg.hide_signout ? 2U : 0U); // 2 = XeFu skips its Xbox Live sign-in
	write_be32(launch_data + 0x0C, cfg.region_flags);
	write_be32(launch_data + LAUNCH_HIDE_SIGNOUT_OFFSET, cfg.hide_signout);
	if (use_logo) {
		memcpy(launch_data + LAUNCH_XEFU_PATH_OFFSET, xefu_launch_path, strlen(xefu_launch_path) + 1);
		snprintf(xefu_launch_path, sizeof(xefu_launch_path), "X:\\xbox_logo.xex");
	}
	memcpy(launch_data + LAUNCH_X_OFFSET, target_x, x_len + 1);
	memcpy(launch_data + LAUNCH_Y_OFFSET, base_dir, y_len + 1);
	memcpy(launch_data + LAUNCH_CACHE_OFFSET, target_cache, cache_len + 1);
	memcpy(launch_data + XBE_PATH_OFFSET, xbe_device_path, xbe_len + 1);

	const uint32_t set_res = XamLoaderSetLaunchData(launch_data, sizeof(launch_data));
	xsdk_log_write("xefu_usb: XamLoaderSetLaunchData -> 0x%08X", (unsigned)set_res);
	if (set_res != ERROR_SUCCESS)
		return 1;

	if (strcmp(cfg.launch_mode, "title") == 0) {
		xsdk_log_write("xefu_usb: launching via XamLoaderLaunchTitle %s (xbe=%s)", xefu_launch_path, xbe_device_path);
		fflush(NULL);
		xsdk_log_close();
		XamLoaderLaunchTitle(xefu_launch_path, 0);
		FILE *ef = fopen("game:/launch_err.txt", "w");
		if (ef) {
			fprintf(ef, "XamLoaderLaunchTitle returned unexpectedly\n");
			fflush(ef);
			fclose(ef);
		}
		return 1;
	}

	HANDLE xam_handle = 0;
	const uint32_t mod_res = XexGetModuleHandle("xam.xex", &xam_handle);
	void *launch_proc = NULL;
	const NTSTATUS proc_st =
		(mod_res == 0 && xam_handle) ? XexGetProcedureAddress(xam_handle, 0x1A5, &launch_proc) : (NTSTATUS)-1;
	if (!NT_SUCCESS(proc_st) || !launch_proc) {
		xsdk_log_write("xefu_usb: failed resolving xam.xex!0x1A5 (mod=0x%08X, st=0x%08X)",
			(unsigned)mod_res, (unsigned)proc_st);
		return 1;
	}

	xsdk_log_write("xefu_usb: launching %s (mount=%s, xbe=%s, proc=0x%08X)",
		xefu_launch_path, game_mount, xbe_device_path, (unsigned)(uintptr_t)launch_proc);
	fflush(NULL);
	xsdk_log_close();

	const XamLoaderLaunchTitleExFn launch_ex = (XamLoaderLaunchTitleExFn)launch_proc;
	const NTSTATUS launch_st = launch_ex(xefu_launch_path, game_mount, NULL, 0);

	FILE *ef = fopen("game:/launch_err.txt", "w");
	if (ef) {
		fprintf(ef, "XamLoaderLaunchTitleEx returned 0x%08X\n", (unsigned)launch_st);
		fflush(ef);
		fclose(ef);
	}
	return 1;
}
