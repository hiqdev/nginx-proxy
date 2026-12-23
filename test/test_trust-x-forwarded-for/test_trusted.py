import pytest
import re


def header_value(text, header):
    m = re.search(fr'(?m)^(?i:{re.escape(header)}): (.*)$', text)
    return m and m.group(1)


@pytest.mark.parametrize('forwarded_for,want', [
    # One hop from a trusted proxy: its view of the client is believed.
    ('1.2.3.4', '1.2.3.4'),
    # The rightmost untrusted address wins: whatever precedes it was
    # supplied by the client and may be forged.
    ('1.2.3.4, 5.6.7.8', '5.6.7.8'),
    # Trusted hops are skipped.
    ('1.2.3.4, 5.6.7.8, 10.1.2.3', '5.6.7.8'),
])
def test_client_ip_from_trusted_proxy(docker_compose, nginxproxy, forwarded_for, want):
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers", headers={'X-Forwarded-For': forwarded_for})
    assert r.status_code == 200
    assert header_value(r.text, 'X-Real-IP') == want
    assert header_value(r.text, 'X-Forwarded-For') == want


def test_client_ip_without_forwarded_for(docker_compose, nginxproxy):
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers")
    assert r.status_code == 200
    real_ip = header_value(r.text, 'X-Real-IP')
    assert real_ip
    assert header_value(r.text, 'X-Forwarded-For') == real_ip


def test_config_has_trusted_proxies(docker_compose, nginxproxy):
    conf = nginxproxy.get_conf().decode()
    for cidr in ('172.16.0.0/12', '192.168.0.0/16', '10.0.0.0/8'):
        assert f"set_real_ip_from {cidr};" in conf
    assert "real_ip_recursive on;" in conf
