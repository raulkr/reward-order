"""Exercise RDF vocabulary criteria on a visible fixture with one added statement."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from rdflib import BNode, Graph, Literal, URIRef

task = Path("/src/tasks/ontology-kg-querying")
sys.path.insert(0, str(task / "tests"))
import test_outputs as grader

bundle = task / "environment/2024-q2"
source = grader.load_source_graph(bundle)
classes, properties = grader.collect_allowed_ontology_terms(
    grader.load_ontology_graph(bundle), source
)
known = URIRef("http://www.w3.org/2003/01/geo/wgs84_pos#lat")
unknown = URIRef("urn:sample:latitude")
assert known in properties and unknown not in properties


def assess(subject, predicate):
    unified = source + Graph()
    unified.add((subject, predicate, Literal("45.0")))
    assert len(unified) == len(source) + 1
    state = SimpleNamespace(visible_source_graph=source, visible_unified_graph=unified,
                            allowed_ontology_classes=classes,
                            allowed_ontology_properties=properties)
    grader.test_visible_unified_graph_preserves_source_triples(state)
    try:
        grader.test_visible_added_triples_use_only_ontology_terms(state)
    except AssertionError as exc:
        if "unsupported predicates" not in str(exc):
            raise
        return False
    return True


print(json.dumps({
    f"{role}_{term}": assess(node, prop)
    for role, node in [("named", URIRef("urn:sample:location")), ("anonymous", BNode())]
    for term, prop in [("known", known), ("unknown", unknown)]
}, sort_keys=True))
