"""Pure signature analysis for the eligibility and voice gate patches."""

import struct

from groups.gates import signatures as sig
from patch_lib import elf, scan


def _find_manager_gates_in_function(body):
    """Scan one function's raw bytes for `ldrb w0,[sp,#0x56]; tbz w0,#0,<imm>`.

    v2.40's compiler stages the EnterpriseAuthValidator.Validate result
    through a stack slot instead of testing a loaded register directly (the
    v2.39-era `ldrb w3,[x0,#8]; tbz w3,#0,...` shape no longer appears at
    all), so this resolves the function by name via pclntab first and only
    then looks for the new shape -- scoped to this one function, so it can't
    false-match anything else in a 235MB binary. v2.40's Validate() tests
    this same stack slot at more than one early-return point, so this
    returns ALL matching `tbz` offsets (relative to `body`), not just the
    first -- every one must be NOPed for the function to always authorize.
    """
    target = sig.LDRB_W0_SP56
    hits = []
    for i in range(0, len(body) - 8, 4):
        if body[i:i + 4] != target:
            continue
        tbz = body[i + 4:i + 8]
        b0, b3 = tbz[0], tbz[3]
        if (b3 == 0x36 and (b0 & 0x1F) == 0) or tbz == sig.NOP_INSN_BYTES:
            hits.append(i + 4)
    return hits


def resolve_manager_tbz_offsets(data):
    """Resolve the file offsets of every manager-gate `tbz` inside Validate()."""
    text = elf.parse_text_section(data, 0)
    if text is None:
        return []
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return []
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    found = scan.find_function(data, pcln, sig.MANAGER_TARGET_FUNC)
    if found is None:
        return []
    entry_off, size = found
    if size <= 0:
        return []
    fn_start = text_base + entry_off
    if not (text_off <= fn_start < text_off + text_sz) or fn_start + size > len(data):
        return []
    body = bytes(data[fn_start:fn_start + size])
    return [fn_start + rel for rel in _find_manager_gates_in_function(body)]


def _resolve_function(data, text, pcln, text_base, text_off, text_sz, name):
    """Resolve `name` via pclntab; return (fn_start, size) or (None, None)."""
    found = scan.find_function(data, pcln, name)
    if found is None:
        return None, None
    entry_off, size = found
    if size <= 0:
        return None, None
    fn_start = text_base + entry_off
    if not (text_off <= fn_start < text_off + text_sz) or fn_start + size > len(data):
        return None, None
    return fn_start, size


def resolve_voice_allowed_entry(data):
    """Resolve the file offset of isVoiceAllowedIn's own entry point."""
    text = elf.parse_text_section(data, 0)
    if text is None:
        return None
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return None
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    fn_start, _ = _resolve_function(
        data, text, pcln, text_base, text_off, text_sz, sig.VOICE_ALLOWED_TARGET_FUNC)
    return fn_start


def resolve_voice_relay_entry(data):
    """Resolve the file offset of isVoiceRelayEnabled's own entry point."""
    text = elf.parse_text_section(data, 0)
    if text is None:
        return None
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return None
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    fn_start, _ = _resolve_function(
        data, text, pcln, text_base, text_off, text_sz, sig.VOICE_RELAY_TARGET_FUNC)
    return fn_start


def _find_sbox_prep_gate_in_function(body):
    """Scan prepareSandbox's own bytes for `mov x6,xzr; tbz w6,#0,<imm>`.

    Both instructions are register-scoped to x6/w6 (Rd/Rt field = low 5 bits
    of byte0), so this can't false-match the function's many other tbz
    checks on other registers. Returns the relative offset of the `tbz`.
    """
    for i in range(0, len(body) - 8, 4):
        insn = body[i:i + 4]
        if insn[1:4] != sig.MOV_X6_XZR:
            continue
        rd = insn[0] & 0x1F
        if rd != 6:
            continue
        tbz = body[i + 4:i + 8]
        b0, b3 = tbz[0], tbz[3]
        if (b3 == 0x36 and (b0 & 0x1F) == 6) or tbz == sig.NOP_INSN_BYTES:
            return i + 4
    return None


def resolve_sbox_prep_tbz_offset(data):
    """Resolve the file offset of the sandbox-disable `tbz` in prepareSandbox()."""
    text = elf.parse_text_section(data, 0)
    if text is None:
        return None
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return None
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    fn_start, size = _resolve_function(
        data, text, pcln, text_base, text_off, text_sz, sig.SBOX_PREP_TARGET_FUNC)
    if fn_start is None:
        return None
    body = bytes(data[fn_start:fn_start + size])
    rel = _find_sbox_prep_gate_in_function(body)
    if rel is None:
        return None
    return fn_start + rel


def _find_sbox_prep_branch_gate_in_function(body):
    """Find the sandbox-reset guard in prepareSandboxWithCache's body.

    Looks for a forward branch whose skip-window resets the sandbox-active
    flag (`strb wzr,[xN,#0xd0]`, STRB_WZR_D0) -- either the original
    register-scoped `tbz w6,#0,<target>` (raw, unpatched), or the
    unconditional `b <target>` this module replaces it with (already
    patched -- the tbz byte pattern is gone once patched, so the "already
    patched" re-check needs its own decode, not just a literal replay of
    the raw one). Returns (raw_candidates, patched_candidates), each a
    list of (site_rel, target_rel).
    """
    raw_candidates = []
    patched_candidates = []
    for i in range(0, len(body) - 8, 4):
        insn = body[i:i + 4]
        w = struct.unpack("<I", insn)[0]
        b0, b3 = insn[0], insn[3]
        if b3 == 0x36 and (b0 & 0x1F) == 6:
            imm = (w >> 5) & 0x3FFF
            if imm & 0x2000:
                imm -= 0x4000
            target = i + imm * 4
            if target > i and target + 4 <= len(body) and sig.STRB_WZR_D0 in body[i + 4:target]:
                raw_candidates.append((i, target))
            continue
        if (w >> 26) == 0b000101:
            imm26 = w & 0x03FFFFFF
            if imm26 & 0x02000000:
                imm26 -= 0x04000000
            target = i + imm26 * 4
            if target > i and target + 4 <= len(body) and sig.STRB_WZR_D0 in body[i + 4:target]:
                patched_candidates.append((i, target))
    return raw_candidates, patched_candidates


def resolve_sbox_prep_branch_gate(data):
    """Resolve prepareSandboxWithCache's v2.41+ branch-gate shape.

    Returns (raw_list, patched_list), each a list of (site_off, target_off).
    """
    text = elf.parse_text_section(data, 0)
    if text is None:
        return [], []
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return [], []
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    fn_start = size = None
    for name in (sig.SBOX_PREP_TARGET_FUNC_V241, sig.SBOX_PREP_TARGET_FUNC):
        fn_start, size = _resolve_function(
            data, text, pcln, text_base, text_off, text_sz, name)
        if fn_start is not None:
            break
    if fn_start is None:
        return [], []
    body = bytes(data[fn_start:fn_start + size])
    raw_rel, patched_rel = _find_sbox_prep_branch_gate_in_function(body)
    raw_abs = [(fn_start + s, fn_start + t) for s, t in raw_rel]
    patched_abs = [(fn_start + s, fn_start + t) for s, t in patched_rel]
    return raw_abs, patched_abs


def resolve_voice_cfg_s2_target(data):
    """Resolve file offset of buildProductAPICustomAgentSpec via Go pclntab."""
    text = elf.parse_text_section(data, 0)
    if text is None:
        return None
    text_off, text_sz = text
    pcln = scan.find_pclntab(data, 0, len(data))
    if pcln is None:
        return None
    text_base = scan.resolve_text_base(data, 0, text_off, pcln)
    found = scan.find_function(data, pcln, sig.VOICE_CFG_S2_TARGET_FUNC)
    if found is None:
        return None
    entry_off, _ = found
    target = text_base + entry_off
    if not (text_off <= target < text_off + text_sz):
        return None
    return target


def analyze(data):
    """Return a dict with raw/patched site offsets. Pure, no IO."""
    raw_cli = [m.start() for m in sig.SIG_CLI.finditer(data)]
    pat_cli = [m.start() for m in sig.PATCHED_CLI.finditer(data)]
    mgr_offs = resolve_manager_tbz_offsets(data)
    raw_mgr = []
    pat_mgr = []
    for mgr_off in mgr_offs:
        cur = bytes(data[mgr_off:mgr_off + 4])
        if cur == sig.NOP_INSN_BYTES:
            pat_mgr.append(mgr_off)
        else:
            raw_mgr.append(mgr_off)
    raw_vrel = [m.start() for m in sig.SIG_VOICE_RELAY.finditer(data)]
    pat_vrel = [m.start() for m in sig.PATCHED_VOICE_RELAY.finditer(data)]
    vrel_entry = resolve_voice_relay_entry(data)
    vrel_is_entry = False
    if vrel_entry is not None and not raw_vrel and not pat_vrel:
        vrel_is_entry = True
        cur = bytes(data[vrel_entry:vrel_entry + len(sig.REPL_VOICE_RELAY_ENTRY)])
        if cur == sig.REPL_VOICE_RELAY_ENTRY:
            pat_vrel = [vrel_entry]
        else:
            raw_vrel = [vrel_entry]
    raw_vall = [m.start() for m in sig.SIG_VOICE_ALLOWED.finditer(data)]
    pat_vall = [m.start() for m in sig.PATCHED_VOICE_ALLOWED.finditer(data)]
    vall_entry = resolve_voice_allowed_entry(data)
    vall_is_entry = False
    if vall_entry is not None and not raw_vall and not pat_vall:
        vall_is_entry = True
        cur = bytes(data[vall_entry:vall_entry + len(sig.REPL_VOICE_ALLOWED_ENTRY)])
        if cur == sig.REPL_VOICE_ALLOWED_ENTRY:
            pat_vall = [vall_entry]
        else:
            raw_vall = [vall_entry]
    raw_vc1 = [m.start() for m in sig.SIG_VOICE_CFG_S1.finditer(data)]
    pat_vc1 = [m.start() for m in sig.PATCHED_VOICE_CFG_S1.finditer(data)]
    raw_vc2 = [m.start() for m in sig.SIG_VOICE_CFG_S2.finditer(data)]
    vc2_target = resolve_voice_cfg_s2_target(data)
    pat_vc2 = []
    stale_vc2 = []
    for m in sig.PATCHED_VOICE_CFG_S2.finditer(data):
        off = m.start()
        if vc2_target is not None:
            expected = sig.build_voice_cfg_s2_repl(off, vc2_target)
            if bytes(data[off:off + len(expected)]) == expected:
                pat_vc2.append(off)
            else:
                stale_vc2.append(off)
        else:
            pat_vc2.append(off)
    raw_sbox_avail = [m.start() for m in sig.SIG_SBOX_AVAIL.finditer(data)]
    pat_sbox_avail = [m.start() for m in sig.PATCHED_SBOX_AVAIL.finditer(data)]
    raw_sbox_init = [m.start() for m in sig.SIG_SBOX_INIT.finditer(data)]
    pat_sbox_init = [m.start() for m in sig.PATCHED_SBOX_INIT.finditer(data)]
    raw_sbox_prep = [m.start() for m in sig.SIG_SBOX_PREP.finditer(data)]
    pat_sbox_prep = [m.start() for m in sig.PATCHED_SBOX_PREP.finditer(data)]
    sbox_prep_tbz = resolve_sbox_prep_tbz_offset(data)
    sbox_prep_is_tbz = False
    sbox_prep_branch = None
    if sbox_prep_tbz is not None and not raw_sbox_prep and not pat_sbox_prep:
        sbox_prep_is_tbz = True
        cur = bytes(data[sbox_prep_tbz:sbox_prep_tbz + 4])
        if cur == sig.NOP_INSN_BYTES:
            pat_sbox_prep = [sbox_prep_tbz]
        else:
            raw_sbox_prep = [sbox_prep_tbz]
    elif not raw_sbox_prep and not pat_sbox_prep:
        raw_branch, patched_branch = resolve_sbox_prep_branch_gate(data)
        if len(raw_branch) + len(patched_branch) == 1:
            sbox_prep_branch = dict(raw_branch + patched_branch)
            if raw_branch:
                raw_sbox_prep = [raw_branch[0][0]]
            else:
                pat_sbox_prep = [patched_branch[0][0]]
    return {
        "raw_cli": raw_cli,
        "raw_mgr": raw_mgr,
        "pat_cli": pat_cli,
        "pat_mgr": pat_mgr,
        "raw_vrel": raw_vrel,
        "pat_vrel": pat_vrel,
        "vrel_is_entry": vrel_is_entry,
        "raw_vall": raw_vall,
        "pat_vall": pat_vall,
        "vall_is_entry": vall_is_entry,
        "raw_vc1": raw_vc1,
        "pat_vc1": pat_vc1,
        "raw_vc2": raw_vc2,
        "pat_vc2": pat_vc2,
        "stale_vc2": stale_vc2,
        "vc2_target": vc2_target,
        "raw_sbox_avail": raw_sbox_avail,
        "pat_sbox_avail": pat_sbox_avail,
        "raw_sbox_init": raw_sbox_init,
        "pat_sbox_init": pat_sbox_init,
        "raw_sbox_prep": raw_sbox_prep,
        "sbox_prep_is_tbz": sbox_prep_is_tbz,
        "sbox_prep_branch": sbox_prep_branch,
        "pat_sbox_prep": pat_sbox_prep,
    }
