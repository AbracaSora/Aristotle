from aristotle_backend.design_seed import seed_design_flow


def test_admin_sees_effective_environment_and_saved_limits(app, client, login, monkeypatch):
    seed_design_flow(app.state.sessions)
    monkeypatch.setenv("ARISTOTLE_MODEL_TIMEOUT", "4.5")
    headers = login("admin")
    url = "/api/v1/admin/provider-settings"
    before = client.get(url, headers=headers).json()
    assert before["active_limits"]["timeout_seconds"] == 4.5
    settings = {"mode": "live", "timeout_seconds": 7, "retries": 0, "daily_annotation_limit": 15}
    receipt = client.patch(url, headers=headers, json=settings)
    receipt.raise_for_status()
    after = client.get(url, headers=headers).json()
    assert receipt.json()["active_limits"] == after["active_limits"]
    assert after["active_limits"] == {
        "timeout_seconds": 7,
        "retries": 0,
        "total_budget_seconds": 65,
        "daily_annotation_limit": 15,
    }
    client.patch(url, headers=headers, json={"mode": "disabled"}).raise_for_status()
    assert client.get(url, headers=headers).json()["active_limits"] is None
