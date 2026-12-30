/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Copyright (C) 2026 Steven Green
 *
 * CalComp DrawingBoard III binary protocol: output formats 21 and 23 (the
 * tablet's Default setup). Pure decoding, no kernel dependencies, so the same code can
 * be unit-tested in userspace against captured packets (see test/).
 *
 * Layout of the 6-byte format 23 packet (GTCO "DrawingBoard III Commands", format 23,
 * confirmed on a model 34180, see NOTES.md):
 *
 *   B1: 1 | C4 | C3 C2 C1 C0 | X15 X14   cursor code C4..C0:
 *                                        C4 = 1: puck button down, C3..C0 = number 0-15
 *                                        C4 = 0: C2..C0 = pen upper/lower/tip
 *   B2: 0 | X13..X7
 *   B3: 0 | X6..X0
 *   B4: 0 | 0 | PR | X17 X16 | Y16 Y15 Y14   PR = 1: out of proximity
 *   B5: 0 | Y13..Y7
 *   B6: 0 | Y6..Y0
 *
 * Only the first byte has bit 7 set, which is how packets are framed. PR is
 * only ever set if "send data out of proximity" is on, which it isn't in the
 * Default setup: the tablet simply stops sending when the tool leaves.
 *
 * Format 21, 7 bytes, with pressure reporting on (ESC%VA1). Unlike format 23 it
 * says which tool it is, even while hovering:
 *
 *   B1: 1 | PR | T2 T1 0 | X16 X15 X14   PR = 1: IN proximity (opposite of 23)
 *                                        T2 T1 = 00 puck, 10 pen, 11 pressure pen
 *   B2-B6: X13..X7, X6..X0, Y16..Y14, Y13..Y7, Y6..Y0
 *   B7: puck, pen:     0 | 0 | BD | C4..C0   BD = button down; pen code as in 23,
 *                                            puck code = button number + 1
 *       pressure pen:  0 | P6..P0            signed, -32 (tip up) to 31
 */
#ifndef _CALCOMP_PROTO_H
#define _CALCOMP_PROTO_H

#define CALCOMP_PACKET_LEN	6
#define CALCOMP_PACKET_LEN_21	7
#define CALCOMP_SYNC		0x80
#define CALCOMP_PUCK_BUTTONS	16

#define CALCOMP_PEN_TIP		0x01
#define CALCOMP_PEN_LOWER	0x02
#define CALCOMP_PEN_UPPER	0x04

#define CALCOMP_PRESSURE_MAX	63	/* pressure is reported as 0 (tip up) to 63 */
#define CALCOMP_PRESSURE_TIP	2	/* from here on the tip counts as down */
#define CALCOMP_PRESSURE_OUT	1023	/* range after calcomp_scale_pressure() */
#define CALCOMP_PRESSURE_FLOOR	56	/* lightest touch; libinput ignores less than 5% */

enum calcomp_tool {
	CALCOMP_TOOL_UNKNOWN,	/* format 23, no button down: pen and puck look the same */
	CALCOMP_TOOL_PEN,
	CALCOMP_TOOL_PUCK,
	CALCOMP_TOOL_PRESSURE_PEN,
};

struct calcomp_packet {
	int x, y;			/* raw tablet coordinates, origin bottom-left */
	enum calcomp_tool tool;
	unsigned int pen_buttons;	/* CALCOMP_PEN_* bitmask */
	int puck_button;		/* 0-15, or -1 if none */
	int pressure;			/* 0-CALCOMP_PRESSURE_MAX, pressure pen only */
	int in_prox;			/* 0 if the packet says the tool has left */
};

/*
 * Splits the byte stream into packets of `len` bytes, starting at a sync byte.
 * short_run counts packets in a row that were exactly one format 23 packet long
 * while format 21 is expected: the tablet was switched off and on, and is back in
 * its Default format.
 */
struct calcomp_framer {
	u8 pkt[CALCOMP_PACKET_LEN_21];
	unsigned int len;
	unsigned int idx;
	unsigned int short_run;
	unsigned long resyncs;		/* packets cut short by a new sync byte */
	unsigned long stray;		/* bytes outside any packet */
};

/* Drop the packet being received. */
static inline void calcomp_frame_drop(struct calcomp_framer *f)
{
	if (f->idx)
		f->resyncs++;
	f->idx = 0;
}

/* Returns 1 when `data` completes the packet in f->pkt. */
static inline int calcomp_frame_byte(struct calcomp_framer *f, u8 data)
{
	if (data & CALCOMP_SYNC) {
		if (f->idx == CALCOMP_PACKET_LEN && f->len == CALCOMP_PACKET_LEN_21)
			f->short_run++;
		calcomp_frame_drop(f);
	} else if (!f->idx) {
		f->stray++;
		return 0;
	}

	f->pkt[f->idx++] = data;
	if (f->idx < f->len)
		return 0;
	f->idx = 0;
	f->short_run = 0;
	return 1;
}

static inline void calcomp_decode_packet(const u8 *p, struct calcomp_packet *r)
{
	r->x = (((p[3] >> 3) & 0x03) << 16) | ((p[0] & 0x03) << 14) | (p[1] << 7) | p[2];
	r->y = ((p[3] & 0x07) << 14) | (p[4] << 7) | p[5];
	r->pen_buttons = 0;
	r->puck_button = -1;
	r->pressure = 0;
	r->in_prox = !(p[3] & 0x20);

	if (p[0] & 0x40) {
		r->tool = CALCOMP_TOOL_PUCK;
		r->puck_button = (p[0] >> 2) & 0x0f;
	} else if (p[0] & 0x1c) {
		r->tool = CALCOMP_TOOL_PEN;
		r->pen_buttons = (p[0] >> 2) & 0x07;
	} else {
		r->tool = CALCOMP_TOOL_UNKNOWN;
	}
}

static inline void calcomp_decode_packet_21(const u8 *p, struct calcomp_packet *r)
{
	int v = p[6] & 0x7f;

	r->x = ((p[0] & 0x07) << 14) | (p[1] << 7) | p[2];
	r->y = ((p[3] & 0x07) << 14) | (p[4] << 7) | p[5];
	r->pen_buttons = 0;
	r->puck_button = -1;
	r->pressure = 0;
	r->in_prox = !!(p[0] & 0x40);

	if (!(p[0] & 0x20)) {
		r->tool = CALCOMP_TOOL_PUCK;
		if ((v & 0x20) && (v & 0x1f) >= 1 && (v & 0x1f) <= CALCOMP_PUCK_BUTTONS)
			r->puck_button = (v & 0x1f) - 1;
	} else if (!(p[0] & 0x10)) {
		r->tool = CALCOMP_TOOL_PEN;
		if (v & 0x20)
			r->pen_buttons = v & 0x07;
	} else {
		r->tool = CALCOMP_TOOL_PRESSURE_PEN;
		if (v & 0x40)
			v -= 0x80;
		v += 32;
		if (v < CALCOMP_PRESSURE_TIP)
			v = 0;
		if (v > CALCOMP_PRESSURE_MAX)
			v = CALCOMP_PRESSURE_MAX;
		r->pressure = v;
		if (v)
			r->pen_buttons = CALCOMP_PEN_TIP;
	}
}

/*
 * Pressure (0-CALCOMP_PRESSURE_MAX) to the reported range, 0-CALCOMP_PRESSURE_OUT.
 * curve 0 is linear, up to 100 (square) makes light touches lighter, down to
 * -100 makes them stronger. Any touch gives at least CALCOMP_PRESSURE_FLOOR.
 */
static inline int calcomp_scale_pressure(int v, int curve)
{
	const int max = CALCOMP_PRESSURE_MAX;
	const int range = CALCOMP_PRESSURE_OUT - CALCOMP_PRESSURE_FLOOR;
	int linear, bent;

	if (v <= 0)
		return 0;
	if (v > max)
		v = max;
	if (curve > 100)
		curve = 100;
	if (curve < -100)
		curve = -100;
	linear = v * max;
	bent = curve >= 0 ? v * v : max * max - (max - v) * (max - v);
	if (curve < 0)
		curve = -curve;
	v = linear * 100 + (bent - linear) * curve;	/* 0 to max * max * 100 */
	return CALCOMP_PRESSURE_FLOOR + v / 100 * range / (max * max);
}

/*
 * Reply to ESC%VS (maximum coordinates). Same 7-bit packing as a packet.
 * Returns 1 if the reply looks valid.
 */
static inline int calcomp_decode_max(const u8 *p, int *max_x, int *max_y)
{
	int i;

	if (!(p[0] & CALCOMP_SYNC))
		return 0;
	for (i = 1; i < CALCOMP_PACKET_LEN; i++)
		if (p[i] & CALCOMP_SYNC)
			return 0;

	*max_x = (((p[3] >> 3) & 0x03) << 16) | ((p[0] & 0x03) << 14) | (p[1] << 7) | p[2];
	*max_y = ((p[3] & 0x07) << 14) | (p[4] << 7) | p[5];

	/* smallest tablet is 12" at >= 200 lpi; fields are at most 18 bits */
	return *max_x >= 1000 && *max_y >= 1000 &&
	       *max_x <= 0x3ffff && *max_y <= 0x3ffff;
}

#endif /* _CALCOMP_PROTO_H */
