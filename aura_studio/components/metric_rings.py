from __future__ import annotations

from dash import html


METRIC_META = [
    {'key': 'x', 'label': 'X', 'subtitle': 'Attention / Neural Drive', 'accent': 'rgba(212,160,23,0.92)', 'max': 2.5},
    {'key': 'q', 'label': 'Q', 'subtitle': 'Emotional Resonance', 'accent': 'rgba(168,212,232,0.92)', 'max': 0.35},
    {'key': 'hce', 'label': 'HCE / ACE', 'subtitle': 'Transcendent Harmony', 'accent': 'rgba(212,160,23,0.92)', 'max': 18.0},
    {'key': 'flow', 'label': 'Resonance Flow', 'subtitle': 'Sustained Immersion', 'accent': 'rgba(168,212,232,0.92)', 'max': 7.0},
]


def _format_metric(key: str, value: object) -> str:
    try:
        number = float(value)
    except Exception:
        number = 0.0
    if key == 'q':
        return f'{number:.3f}'
    return f'{number:.1f}'


def _descriptor(key: str, value: object) -> str:
    try:
        number = float(value)
    except Exception:
        number = 0.0
    if key == 'hce':
        if number >= 12:
            return 'Transcendent peak'
        if number >= 5:
            return 'Goosebumps zone'
        return 'Quiet build'
    if key == 'flow':
        if number >= 6:
            return 'Resonance lock'
        if number >= 3:
            return 'Field rising'
        return 'Still opening'
    if key == 'q':
        if number >= 0.18:
            return 'Deep resonance'
        if number >= 0.06:
            return 'Emotion blooming'
        return 'Language gathering'
    if number >= 1.7:
        return 'Locked in'
    if number >= 1.3:
        return 'Steady engagement'
    return 'Attention soft'


def _progress(value: object, max_value: float) -> float:
    try:
        number = float(value)
    except Exception:
        number = 0.0
    if max_value <= 0:
        return 0.0
    return max(0.0, min(1.0, number / max_value))


def build_metric_rings(metrics: dict | None = None, variant: str = 'default') -> html.Div:
    metrics = metrics or {}
    wrapper_class = f'aura-metric-rings variant-{variant}'
    children = []
    for meta in METRIC_META:
        key = meta['key']
        progress = _progress(metrics.get(key), float(meta['max']))
        children.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(className='aura-ring-halo'),
                            html.Div(
                                [
                                    html.Div(meta['label'], className='aura-metric-label'),
                                    html.Div(_format_metric(key, metrics.get(key)), className='aura-metric-value'),
                                ],
                                className='aura-ring-core',
                            ),
                        ],
                        className='aura-ring-shell',
                        style={
                            '--ring-progress': f'{progress * 360:.1f}deg',
                            '--ring-accent': meta['accent'],
                        },
                    ),
                    html.Div(
                        [
                            html.Div(meta['subtitle'], className='aura-metric-subtitle'),
                            html.Div(_descriptor(key, metrics.get(key)), className='aura-ring-descriptor'),
                        ],
                        className='aura-ring-copy',
                    ),
                ],
                className=f'aura-metric-ring aura-metric-{key}',
            )
        )
    return html.Div(children, className=wrapper_class)
