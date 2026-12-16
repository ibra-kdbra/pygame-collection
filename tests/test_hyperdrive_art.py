"""Hyperdrive's art for the engine remake: meshes that face outwards and five sector worlds."""


from arcadium.engine import mesh
from arcadium.games.hyperdrive import art3d


def test_lofted_meshes_face_outwards():
    for data in (mesh.loft(art3d.ship_rings()), art3d.pyramid_mesh(), art3d.crystal_mesh()):
        centre = data.positions.mean(axis=0)
        outward = ((data.positions - centre) * data.normals).sum(axis=1)
        assert (outward > 0).mean() > 0.95


def test_mountains_face_the_ship():
    data = art3d.ridge_mesh(3)
    assert (data.normals[:, 2] > 0).mean() > 0.9          # towards +z, where the ship comes from
    assert data.positions[:, 1].min() >= 0.0


def test_five_sectors_cycle_and_differ():
    keys = [art3d.sector_for(n).key for n in range(10)]
    assert keys[:5] == ["dusk", "emerald", "solar", "ice", "abyss"] and keys[5:] == keys[:5]
    sceneries = {s.scenery for s in art3d.SECTORS}
    assert len(sceneries) == 5
    assert all(len(s.obs) == 3 for s in art3d.SECTORS)

