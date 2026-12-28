from scripts.report_department_units import summarise

FIN, OTHER = 1, 2


def body(body_id, name, department=FIN, parent=None):
    return {"id": body_id, "name": name, "department_id": department, "parent_id": parent}


BODIES = [body(FIN, "Department of Finance"), body(OTHER, "Department of Health", OTHER),
          body(10, "Owned Ltd", parent=11), body(11, "Agency A"), body(12, "Agency B"), body(13, "Agency C"),
          body(20, "Health Board", OTHER)]


def unit(key, department=FIN, status="none_found"):
    return {"unit_key": key, "department_id": department, "body_link_status": status}


def link(body_id, link_type, key="1/a"):
    return {"unit_key": key, "public_body_id": body_id, "link_type": link_type}


def test_counts():
    units = [unit("1/a", status="linked"), unit("1/b", status="general_remit"), unit("1/c"),
             unit("2/a", OTHER)]
    links = [link(11, "oversees"), link(12, "names"), link(13, "same_as")]
    finance, health = summarise(units, links, BODIES)
    assert finance["department"] == "Department of Finance"
    assert (finance["units"], finance["aegis_bodies"], finance["child_bodies"]) == (3, 3, 1)
    assert finance["links_by_type"] == {"oversees": 1, "names": 1, "same_as": 1}
    assert (finance["units_general_remit"], finance["units_none_found"]) == (1, 1)
    # 'names' says nothing about responsibility; a child body is overseen through its parent.
    assert finance["bodies_without_unit"] == ["Agency B"]
    assert health["bodies_without_unit"] == ["Health Board"] and health["links_by_type"] == {}


def test_link_from_another_department_covers_the_body():
    finance, health = summarise([unit("1/a"), unit("2/a", OTHER, "linked")], [link(11, "oversees", "2/a")], BODIES)
    assert "Agency A" not in finance["bodies_without_unit"]
    assert health["links_by_type"] == {"oversees": 1}
