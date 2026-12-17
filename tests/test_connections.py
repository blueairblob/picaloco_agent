"""connections.test_target(): the Supabase check is an agent_ping through the REST API."""
import connections
import local_config
import target_config
from agent_api_client import AgentApiError, KeyRejected


class FakeClient:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def rpc(self, name, payload):
        self.calls.append((name, payload))
        if self.error:
            raise self.error
        return self.result

    def license_hint(self):
        return "abcd"


def use(monkeypatch, client):
    local_config.save_registration_key("11111111-2222-3333-4444-55556666abcd")
    monkeypatch.setattr(target_config, "api_client", lambda: client)


def test_target_ok_shows_key_hint(monkeypatch):
    client = FakeClient(result={"license_id": "x", "label": "picaloco"})
    use(monkeypatch, client)
    assert connections.test_target() == (True, "Connected (API, key …abcd)")
    assert client.calls == [("agent_ping", {})]


def test_target_key_rejected_exact_copy(monkeypatch):
    use(monkeypatch, FakeClient(error=KeyRejected()))
    assert connections.test_target() == (
        False, "This registration key was rejected. Ask the Picaloco team for a new one.")


def test_target_other_error(monkeypatch):
    use(monkeypatch, FakeClient(error=AgentApiError("server unreachable: timed out")))
    assert connections.test_target() == (False, "server unreachable: timed out")


def test_target_without_key_makes_no_call(monkeypatch):
    monkeypatch.setattr(target_config, "api_client",
                        lambda: (_ for _ in ()).throw(AssertionError("called without a key")))
    ok, detail = connections.test_target()
    assert not ok and "registration key" in detail.lower()
