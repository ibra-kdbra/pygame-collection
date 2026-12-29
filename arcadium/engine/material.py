"""Physically based materials (the glTF 2.0 metallic-roughness model).

A material is a set of factors, each optionally multiplied by a texture:

* ``base_color`` (sRGB 0-255, alpha 0-1) times ``base_color_tex`` (sRGB);
* ``metallic`` and ``roughness`` times ``metal_rough_tex`` (blue = metal, green = rough);
* ``normal_tex`` (tangent space, green up) scaled by ``normal_scale``;
* ``occlusion_tex`` (red) mixed in by ``occlusion_strength``;
* ``emissive`` (sRGB) times ``emissive_strength`` times ``emissive_tex``: light the
  surface gives off itself, which blooms above 1.

``alpha_mode`` is ``"opaque"``, ``"mask"`` (cut out below ``alpha_cutoff``),
``"blend"`` (see-through, drawn after everything solid) or ``"add"`` (light added
on top of what is behind it: beams, shafts of moonlight, flames; never a shadow).

``rim`` (sRGB) times ``rim_strength`` is a glow along the silhouette, hugging it
tighter the higher ``rim_power``: moonlight round a figure, or a ghost's edge. A
blended surface also turns solid towards its rim. ``casts_shadow`` off suits ghosts and
thin veils, whose own shadow would streak them; ``single_layer`` keeps a see-through
body's folds and far side from showing through its near side. ``shadow_only`` is never seen
at all: a plain stand-in that casts the shadow of something too detailed to draw for every lamp.

``refraction`` above 1 makes a blended surface the skin of something solid and clear, bending what is
seen through it: 1.5 for glass, 1.33 for water, 2.4 for a diamond. ``thickness`` is how wide the thing
is, in metres. It works for balls and for anything cut roughly as deep as it is wide. The base colour
is what light turns into on its way through, roughness frosts it, and solid things inside it show too.

``translucency`` (0-1) lets light through a thin thing to its other side: leaves, petals, paper, cloth.

``ground_light`` (0-1 and more) is how much of the renderer's ``ground`` it shows: the light that any number of glowing things
throw on a flat floor (``groundlight.GroundLight``).

``sunlit`` (0-1) is how much of the sun's own light it throws back. Water that mirrors a sun or a moon drawn in the scene needs
little: it shows that one already.

``uv_shift`` slides the material's pictures along, for water that flows.

``sway`` is how far the renderer's wind carries the tips of a plant, in metres. A plant's picture runs up it:
``uv.y`` is 1 at the root, which holds still, and 0 at the tip. ``trodden`` (0-1) is how much darker it is
where something has rolled over it (``Renderer3D.tread``); a plant that nothing rolls over has none.

``soft`` lets a see-through surface fade out over so many metres where it comes up against something
solid, instead of being cut off there in a hard line: clouds, mist, smoke and dust on cards.

``planar_reflection`` (0-1) makes a flat surface mirror the scene above it, when the
renderer has a reflection plane at its height: wet roads, polished floors, water. Clear water can have both: ``blend``
with a ``soft`` of a few metres is clear at the shore and thickens with its depth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

ALPHA_MODES = ("opaque", "mask", "blend", "add")


@lru_cache(maxsize=4096)                 # asked for the same few colours every frame
def srgb_to_linear(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


@dataclass
class Material:
    name: str = ""
    base_color: tuple = (255, 255, 255)
    alpha: float = 1.0
    metallic: float = 0.0
    roughness: float = 0.6
    emissive: tuple = (0, 0, 0)
    emissive_strength: float = 1.0
    normal_scale: float = 1.0
    occlusion_strength: float = 1.0
    alpha_mode: str = "opaque"
    alpha_cutoff: float = 0.5
    double_sided: bool = False
    uv_scale: tuple = (1.0, 1.0)
    uv_shift: tuple = (0.0, 0.0)
    refraction: float = 0.0              # 0: not a solid clear thing; or how strongly it bends light
    thickness: float = 0.1
    translucency: float = 0.0
    sway: float = 0.0                    # 0: stiff; or how far a full wind moves the tips, in metres
    trodden: float = 0.0
    soft: float = 0.0                    # 0: cut off where it meets something solid; or how far off that it begins to fade
    planar_reflection: float = 0.0
    ground_light: float = 0.0            # how much it shows of the light in ``Renderer3D.ground``
    sunlit: float = 1.0                  # how much it throws back of the sun itself; less for water that already mirrors a sun in the scene
    casts_shadow: bool = True            # False: light passes through it (ghosts)
    shadow_only: bool = False            # a stand-in: casts a shadow, and is never seen itself
    single_layer: bool = False           # see-through, but its own far side never shows through its near side
    fog: float = 1.0                     # how much the scene's fog hides it (0: sky props that stay crisp)
    rim: tuple = (0, 0, 0)
    rim_strength: float = 0.0            # 0: no rim
    rim_power: float = 3.0
    base_color_tex: object = None
    metal_rough_tex: object = None
    normal_tex: object = None
    occlusion_tex: object = None
    emissive_tex: object = None
    extras: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.alpha_mode not in ALPHA_MODES:
            raise ValueError(f"alpha_mode must be one of {ALPHA_MODES}, not {self.alpha_mode!r}")

    @property
    def base_linear(self) -> tuple[float, float, float, float]:
        r, g, b = (srgb_to_linear(c) for c in self.base_color[:3])
        return (r, g, b, float(self.alpha))

    @property
    def emissive_linear(self) -> tuple[float, float, float]:
        k = float(self.emissive_strength)
        return tuple(srgb_to_linear(c) * k for c in self.emissive[:3])

    @property
    def rim_linear(self) -> tuple[float, float, float]:
        k = float(self.rim_strength)
        return tuple(srgb_to_linear(c) * k for c in self.rim[:3])

    @property
    def transparent(self) -> bool:
        return self.alpha_mode in ("blend", "add")

    @property
    def clear(self) -> bool:
        """Whether what is behind it is seen bent (``refraction``)."""
        return self.refraction > 1.0 and self.alpha_mode == "blend"
