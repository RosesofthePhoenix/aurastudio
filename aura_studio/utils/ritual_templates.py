from __future__ import annotations

from datetime import datetime
from typing import Dict, List


MATERIAL_KEYWORDS = {
    'clarity': 'Bolivianita for clarity',
    'protection': 'Obsidian for protection',
    'courage': 'Liquid gold thread for courage',
    'devotion': 'Crimson silk for devotion',
    'veil': 'Sheer shadow organza for a living veil',
    'earth': 'Smoked crystal and dark bronze for grounding',
    'obsidian': 'Obsidian fracture lines for protection',
    'gold': 'Liquid gold braiding for sovereignty',
}

ARCHETYPES = [
    ('protection', 'Guardian Veil'),
    ('clarity', 'Oracle Bloom'),
    ('transformation', 'Metamorph Bloom'),
    ('courage', 'Sovereign Flame'),
    ('love', 'Devotional Halo'),
    ('grief', 'Mourning Cathedral'),
]

INTEGRATION_PROMPTS = [
    'Place the piece in both hands before wearing it and breathe for three slow counts.',
    'Name one intention aloud before the piece touches the body.',
    'After wearing, return it to shadowed stillness so the field can close gently.',
]

PACKAGING_STEPS = [
    'Wrap the piece in black tissue and a protective veil layer.',
    'Place the energetic note above the piece so the words arrive first.',
    'Seal the box with the final intention before closing it.',
]

PRODUCTION_REMINDERS = [
    'Stay with the slowness. If the flow drops, step back before adjusting the structure.',
    'Touch materials only after the shoulders and breath soften again.',
    'Photograph only the transitions that feel meaningful, not every mechanical step.',
]


def _metric(value: object, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return fallback


def greeting_line(metrics: Dict[str, object], name: str = 'Val') -> str:
    hour = datetime.now().hour
    if hour < 12:
        greeting = 'Good morning'
    elif hour < 18:
        greeting = 'Good afternoon'
    else:
        greeting = 'Good evening'
    hce = _metric(metrics.get('hce'))
    return f'{greeting}, {name}. Your aura is currently at {hce:.1f} HCE.'


def _material_affinities(text: str) -> List[str]:
    lowered = (text or '').lower()
    matches = [label for keyword, label in MATERIAL_KEYWORDS.items() if keyword in lowered]
    if matches:
        return matches[:4]
    return [
        'Bolivianita for clarity',
        'Obsidian for protection',
        'Liquid gold thread for coherence',
    ]


def _archetype(text: str) -> str:
    lowered = (text or '').lower()
    for keyword, label in ARCHETYPES:
        if keyword in lowered:
            return label
    return 'Nocturne Oracle'


def _emotional_frequency(metrics: Dict[str, object]) -> str:
    flow = _metric(metrics.get('flow'))
    hce = _metric(metrics.get('hce'))
    q = _metric(metrics.get('q'))
    if hce >= 12 or flow >= 6:
        return 'Transcendent harmony'
    if q >= 0.18 or flow >= 4:
        return 'Resonant lift'
    if q >= 0.06:
        return 'Gathering depth'
    return 'Quiet opening'


def build_aura_map(intention_text: str, metrics: Dict[str, object], client_name: str = '') -> Dict[str, object]:
    seed = (intention_text or '').strip() or 'A ritual seeking form.'
    archetype = _archetype(seed)
    emotional_frequency = _emotional_frequency(metrics)
    material_affinities = _material_affinities(seed)
    subject = client_name or 'the wearer'
    poetic_text = (
        f'For {subject}, the field opens as {archetype.lower()} with {emotional_frequency.lower()}. '
        f'The piece wants contrast, depth, and a protective edge that still breathes.'
    )
    return {
        'archetypal_signature': archetype,
        'emotional_frequency': emotional_frequency,
        'material_affinities': material_affinities,
        'poetic_text': poetic_text,
    }


def build_client_proxy(designer_metrics: Dict[str, object], aura_map: Dict[str, object] | None) -> Dict[str, float | str]:
    aura_map = aura_map or {}
    archetype = str(aura_map.get('archetypal_signature') or 'Nocturne Oracle')
    flow = max(2.0, _metric(designer_metrics.get('flow')) * 0.72)
    hce = max(1.5, _metric(designer_metrics.get('hce')) * 0.6)
    q = max(0.02, _metric(designer_metrics.get('q')) * 0.9)
    x = max(1.0, _metric(designer_metrics.get('x')) * 0.88)
    match_score = max(62.0, min(96.0, 62.0 + flow * 4.0 + hce * 0.9 + q * 40.0))
    return {
        'archetype': archetype,
        'x': round(x, 2),
        'q': round(q, 3),
        'hce': round(hce, 2),
        'flow': round(flow, 2),
        'match_score': round(match_score, 1),
    }


def coherence_score(metric_summary: Dict[str, object] | None) -> float:
    metric_summary = metric_summary or {}
    reliability = _metric(metric_summary.get('reliability_pct'))
    peak_flow = _metric(metric_summary.get('peak_flow'))
    peak_hce = _metric(metric_summary.get('peak_hce'))
    current_q = _metric(metric_summary.get('current_q'))
    score = 28.0 + (reliability * 0.35) + (peak_flow * 6.5) + (peak_hce * 1.6) + (current_q * 45.0)
    return round(max(0.0, min(100.0, score)), 1)


def build_delivery_note(manifest: Dict[str, object]) -> str:
    client_name = manifest.get('client_name') or 'Beloved wearer'
    piece_name = manifest.get('piece_name') or 'Untitled Aura Piece'
    aura_map = manifest.get('aura_map') or {}
    archetype = aura_map.get('archetypal_signature') or 'Nocturne Oracle'
    frequency = aura_map.get('emotional_frequency') or 'resonant lift'
    return (
        f'{client_name},\n\n'
        f'{piece_name} was completed in verified resonance and sealed as {archetype}. '
        f'Its field holds {frequency.lower()}, asking for slowness, presence, and trust in your own timing. '
        f'Wear it when you want the invisible to stand beside you in form.'
    )


def build_revelation_summary(manifest: Dict[str, object]) -> str:
    piece_name = manifest.get('piece_name') or 'This piece'
    metric_summary = manifest.get('metric_summary') or {}
    peak_hce = _metric(metric_summary.get('peak_hce'))
    peak_flow = _metric(metric_summary.get('peak_flow'))
    return (
        f'{piece_name} reached a peak field of {peak_hce:.1f} HCE and sustained {peak_flow:.1f} Resonance Flow '
        f'during its strongest moments. The process moved from invocation into form without breaking the aura.'
    )


def build_calibration_summary(manifest: Dict[str, object]) -> str:
    score = coherence_score(manifest.get('metric_summary'))
    aura_map = manifest.get('aura_map') or {}
    return (
        f'Calibration reads {score:.1f}/100. The strongest signature remains '
        f"{str(aura_map.get('archetypal_signature') or 'Nocturne Oracle')}, with the field staying coherent through the latest session."
    )


def integration_prompt_lines() -> List[str]:
    return list(INTEGRATION_PROMPTS)


def delivery_packaging_steps() -> List[str]:
    return list(PACKAGING_STEPS)


def production_prompt_lines() -> List[str]:
    return list(PRODUCTION_REMINDERS)
