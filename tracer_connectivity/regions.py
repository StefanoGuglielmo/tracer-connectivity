"""User-selected regions.

A region is an atlas structure ("ENT", "909") or a named group of non-overlapping
structures ("PHR=ENT+POR"); group values are the sum of their members. Regions must be
at or above the analysis level (the partition used for injection QC and ranking) and
must not overlap each other.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    name: str
    ids: tuple

    @property
    def is_group(self):
        return len(self.ids) > 1


def parse(spec, ontology):
    name, members = spec.split("=", 1) if "=" in spec else ("", spec)
    ids = tuple(ontology.lookup(m) for m in members.split("+") if m.strip())
    if not ids:
        raise ValueError(f"Empty region: {spec!r}")
    return Region(name.strip() or "+".join(ontology.acronym(i) for i in ids), ids)


def partition_cover(ontology, sid):
    """Partition structures that make up `sid`."""
    if ontology.is_excluded(sid):
        raise ValueError(f"{ontology.acronym(sid)} is part of "
                         f"{', '.join(ontology.excluded.values())}, which are excluded.")
    part = ontology.partition_ids()
    if sid in part:
        return {sid}
    parents = [p for p in ontology.id_path(sid)[:-1] if p in part]
    if parents:
        raise ValueError(f"{ontology.acronym(sid)} is finer than the analysis level used "
                         f"for injection QC and ranking; use {ontology.acronym(parents[-1])}.")
    cover = part & ontology.descendants(sid)
    if not cover:
        raise ValueError(f"{ontology.acronym(sid)} contains no structure of the analysis level.")
    return cover


def resolve(source_specs, target_specs, ontology):
    """Parse and validate region specs; targets default to the sources."""
    if not source_specs:
        raise ValueError("Choose at least one source region.")
    sources = [parse(s, ontology) for s in source_specs]
    targets = [parse(s, ontology) for s in (target_specs or source_specs)]

    for label, group in (("source", sources), ("target", targets)):
        names = [r.name for r in group]
        if len(set(names)) != len(names):
            raise ValueError(f"Duplicate {label} regions: {names}")
        for name in names:
            if set(name) & set('\\/:*?"<>|'):
                raise ValueError(f"Region name {name!r} contains characters not allowed "
                                 "in file names")

    by_name = {}
    for r in sources + targets:
        if by_name.get(r.name, r).ids != r.ids:
            raise ValueError(f"Region name {r.name!r} is used for two different definitions")
        by_name[r.name] = r

    covers = {}
    for r in by_name.values():
        cover = set()
        for sid in r.ids:
            part = partition_cover(ontology, sid)
            if cover & part:
                raise ValueError(f"Members of {r.name} overlap each other")
            cover |= part
        covers[r.name] = cover

    names = list(covers)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if covers[a] & covers[b]:
                raise ValueError(f"Regions {a} and {b} overlap; the same tissue would be "
                                 "counted twice.")

    taken = set().union(*covers.values())
    clash = {ontology.acronym(s) for s in ontology.partition_ids() - taken} & set(names)
    if clash:
        raise ValueError(f"Region names clash with other structures' acronyms: {sorted(clash)}")
    return sources, targets


def partition(regions, ontology):
    """Map every partition structure to its region name, or to its own acronym."""
    labels = {sid: ontology.acronym(sid) for sid in ontology.partition_ids()}
    for r in regions:
        for member in r.ids:
            for sid in partition_cover(ontology, member):
                labels[sid] = r.name
    return labels


def all_regions(sources, targets):
    """Sources then targets, each region once."""
    seen = {}
    for r in sources + targets:
        seen.setdefault(r.name, r)
    return list(seen.values())


def pool_units(sources, targets, ontology):
    """Whole-brain units for ranking: the selected regions, plus every other partition
    structure on its own, so no tissue is counted twice."""
    regions = all_regions(sources, targets)
    labels = partition(regions, ontology)
    names = {r.name for r in regions}
    units = list(regions)
    for sid in sorted(ontology.partition_ids()):
        if labels[sid] not in names:
            units.append(Region(labels[sid], (sid,)))
    return units
