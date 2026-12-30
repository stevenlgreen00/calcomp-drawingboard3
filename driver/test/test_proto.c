// SPDX-License-Identifier: GPL-2.0
/*
 * Userspace test for calcomp_proto.h: decodes every packet from the real
 * tablet captures (see make_vectors.py) and checks tool, buttons and
 * coordinates against what the capture step asked for.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned char u8;
#include "calcomp_proto.h"

#define MAX_BOX_STEPS 16

struct box_step {
	char name[64];
	int hits, total;
};

static struct box_step box_steps[MAX_BOX_STEPS];
static int n_box_steps;

static struct box_step *box_step(const char *name)
{
	int i;

	for (i = 0; i < n_box_steps; i++)
		if (!strcmp(box_steps[i].name, name))
			return &box_steps[i];
	if (n_box_steps == MAX_BOX_STEPS) {
		fprintf(stderr, "too many corner steps\n");
		exit(2);
	}
	snprintf(box_steps[n_box_steps].name, sizeof(box_steps[0].name), "%s", name);
	return &box_steps[n_box_steps++];
}

/* "1|2|3" -> is mask one of them? */
static int mask_allowed(const char *list, unsigned int mask)
{
	char buf[64], *tok, *save;

	snprintf(buf, sizeof(buf), "%s", list);
	for (tok = strtok_r(buf, "|", &save); tok; tok = strtok_r(NULL, "|", &save))
		if ((unsigned int)atoi(tok) == mask)
			return 1;
	return 0;
}

/* Format 21 packets of all three tools (see make_vectors_21.py) */
static int test_21(const char *path)
{
	char hex[16], step[64];
	int tool, pen, puck, pressure, x, y, i, n = 0, fail = 0, seen[4] = { 0 };
	FILE *f = fopen(path, "r");

	if (!f) {
		perror(path);
		return 1;
	}
	while (fscanf(f, "%15s %d %d %d %d %d %d %63s",
		      hex, &tool, &pen, &puck, &pressure, &x, &y, step) == 8) {
		struct calcomp_packet p;
		u8 pkt[CALCOMP_PACKET_LEN_21];

		for (i = 0; i < CALCOMP_PACKET_LEN_21; i++) {
			unsigned int b;

			sscanf(hex + 2 * i, "%2x", &b);
			pkt[i] = b;
		}
		calcomp_decode_packet_21(pkt, &p);
		n++;
		seen[tool]++;
		if ((int)p.tool != tool || (int)p.pen_buttons != pen || p.puck_button != puck ||
		    p.pressure != pressure || p.x != x || p.y != y || !p.in_prox) {
			if (++fail <= 20)
				printf("FAIL %s %s: got tool %d pen %u puck %d pressure %d x %d y %d\n",
				       step, hex, p.tool, p.pen_buttons, p.puck_button,
				       p.pressure, p.x, p.y);
		}
	}
	fclose(f);
	for (i = 1; i < 4; i++)
		if (!seen[i])
			fail++;
	printf("format 21: %d packets (pen %d, puck %d, pressure pen %d), %d failures\n",
	       n, seen[1], seen[2], seen[3], fail);
	return fail;
}

/*
 * Run a vector file's packets through the framer as one byte stream. Returns the
 * number of packets found, and the longest run of short ones.
 */
static int frame_file(const char *path, unsigned int src_len, unsigned int want_len,
		      unsigned int *max_run)
{
	struct calcomp_framer fr = { .len = want_len };
	char line[256];
	unsigned int i, b;
	int n = 0;
	FILE *f = fopen(path, "r");

	*max_run = 0;
	if (!f)
		return -1;
	while (fgets(line, sizeof(line), f)) {
		for (i = 0; i < src_len; i++) {
			sscanf(line + 2 * i, "%2x", &b);
			n += calcomp_frame_byte(&fr, b);
			if (fr.short_run > *max_run)
				*max_run = fr.short_run;
		}
	}
	fclose(f);
	return n;
}

/* A power cycle (format 23 while 21 is expected) must show, and nothing else may. */
static int test_framer(const char *f23, const char *f21)
{
	unsigned int run;
	int n, n21, fail = 0;

	n = frame_file(f23, 6, 6, &run);
	if (n <= 0 || run) {
		printf("FAIL framer, format 23: %d packets, short run %u\n", n, run);
		fail++;
	}
	n21 = frame_file(f21, 7, 7, &run);
	if (n21 <= 0 || run) {
		printf("FAIL framer, format 21: %d packets, short run %u\n", n21, run);
		fail++;
	}
	if (frame_file(f23, 6, 7, &run) || (int)run != n - 1) {
		printf("FAIL framer, format 23 while expecting 21: short run %u of %d\n", run, n);
		fail++;
	}
	printf("framer: %d format 23 and %d format 21 packets, %d failures\n", n, n21, fail);
	return fail;
}

int main(int argc, char **argv)
{
	char hex[16], btn[32], step[64];
	int tool, x, y, xlo, xhi, ylo, yhi;
	int n = 0, fail = 0, i, max_x, max_y;
	FILE *f;

	if (argc != 3) {
		fprintf(stderr, "usage: %s vectors.txt vectors_21.txt\n", argv[0]);
		return 2;
	}
	f = fopen(argv[1], "r");
	if (!f) {
		perror(argv[1]);
		return 2;
	}

	while (fscanf(f, "%15s %d %31s %d %d %d %d %d %d %63s",
		      hex, &tool, btn, &x, &y, &xlo, &xhi, &ylo, &yhi, step) == 10) {
		struct calcomp_packet p;
		u8 pkt[CALCOMP_PACKET_LEN];
		int ok = 1;

		for (i = 0; i < CALCOMP_PACKET_LEN; i++) {
			unsigned int b;

			sscanf(hex + 2 * i, "%2x", &b);
			pkt[i] = b;
		}
		calcomp_decode_packet(pkt, &p);
		n++;

		if ((int)p.tool != tool)
			ok = 0;
		else if (tool == CALCOMP_TOOL_PUCK && p.puck_button != atoi(btn))
			ok = 0;
		else if (tool == CALCOMP_TOOL_PEN && !mask_allowed(btn, p.pen_buttons))
			ok = 0;
		else if (tool == CALCOMP_TOOL_UNKNOWN && (p.pen_buttons || p.puck_button != -1))
			ok = 0;
		if (p.x != x || p.y != y)
			ok = 0;
		if (p.x < 0 || p.x > 17999 || p.y < 0 || p.y > 11999)
			ok = 0;

		/* corner steps: some packets must land in the corner (the user moved there) */
		if (xlo != 0 || xhi != 17999 || ylo != 0 || yhi != 11999) {
			struct box_step *b = box_step(step);

			b->total++;
			if (p.x >= xlo && p.x <= xhi && p.y >= ylo && p.y <= yhi)
				b->hits++;
		}

		if (!ok) {
			fail++;
			if (fail <= 20)
				printf("FAIL %s %s: want tool %d btn %s x %d y %d, got tool %d pen %u puck %d x %d y %d\n",
				       step, hex, tool, btn, x, y, p.tool, p.pen_buttons,
				       p.puck_button, p.x, p.y);
		}
	}
	fclose(f);

	for (i = 0; i < n_box_steps; i++) {
		printf("corner %-14s %4d of %4d packets in the corner\n", box_steps[i].name,
		       box_steps[i].hits, box_steps[i].total);
		if (!box_steps[i].hits)
			fail++;
	}

	/* ESC%VS reply from the real tablet: 18000 x 12000 */
	{
		const u8 vs[] = { 0x81, 0x0c, 0x50, 0x20, 0x5d, 0x60 };
		const u8 bad[] = { 0x81, 0x0c, 0x90, 0x20, 0x5d, 0x60 };

		if (!calcomp_decode_max(vs, &max_x, &max_y) || max_x != 18000 || max_y != 12000) {
			printf("FAIL ESC%%VS decode: got %d x %d\n", max_x, max_y);
			fail++;
		}
		if (calcomp_decode_max(bad, &max_x, &max_y)) {
			printf("FAIL ESC%%VS reply with a sync byte inside was accepted\n");
			fail++;
		}
	}

	fail += test_21(argv[2]);
	fail += test_framer(argv[1], argv[2]);

	/* one lost byte in format 21 is one short packet, not a power cycle */
	{
		const u8 pk[7] = { 0xf0, 1, 2, 3, 4, 5, 6 };
		struct calcomp_framer fr = { .len = CALCOMP_PACKET_LEN_21 };
		int good = 0, j;

		for (i = 0; i < 20; i++)
			for (j = 0; j < 7; j++)
				if (!(i % 2 && j == 3))
					good += calcomp_frame_byte(&fr, pk[j]);
		if (good != 10 || fr.short_run > 1) {
			printf("FAIL framer, lost bytes: %d packets, short run %u\n",
			       good, fr.short_run);
			fail++;
		}
	}

	/* pressure curves: 0 stays 0, every touch registers, never decreasing, full range */
	for (i = -150; i <= 150; i += 25) {
		int v, prev = 0;

		for (v = 0; v <= CALCOMP_PRESSURE_MAX; v++) {
			int out = calcomp_scale_pressure(v, i);

			if (out < prev || (v && out < CALCOMP_PRESSURE_FLOOR) || (!v && out)) {
				printf("FAIL pressure %d curve %d: %d after %d\n", v, i, out, prev);
				fail++;
			}
			prev = out;
		}
		if (prev != CALCOMP_PRESSURE_OUT) {
			printf("FAIL full pressure with curve %d: %d\n", i, prev);
			fail++;
		}
	}
	if (calcomp_scale_pressure(20, 100) >= calcomp_scale_pressure(20, 0) ||
	    calcomp_scale_pressure(20, -100) <= calcomp_scale_pressure(20, 0)) {
		printf("FAIL pressure curve direction\n");
		fail++;
	}

	printf("%d packets, %d failures\n", n, fail);
	return fail ? 1 : (n ? 0 : 1);
}
