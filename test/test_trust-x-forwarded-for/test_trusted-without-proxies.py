import pytest
import re


def header_value(text, header):
    m = re.search(fr'(?m)^(?i:{re.escape(header)}): (.*)$', text)
    return m and m.group(1)


def peer_ip(nginxproxy):
    """The address nginx-proxy sees the test client connect from."""
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers")
    assert r.status_code == 200
    return header_value(r.text, 'X-Real-IP')


@pytest.mark.parametrize('forwarded_for', [
    '1.2.3.4',
    '1.2.3.4, 5.6.7.8',
])
def test_client_supplied_forwarded_for_is_ignored(docker_compose, nginxproxy, forwarded_for):
    peer = peer_ip(nginxproxy)
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers", headers={'X-Forwarded-For': forwarded_for})
    assert r.status_code == 200
    assert header_value(r.text, 'X-Real-IP') == peer
    assert header_value(r.text, 'X-Forwarded-For') == peer


def test_config_has_no_realip(docker_compose, nginxproxy):
    conf = nginxproxy.get_conf().decode()
    assert "set_real_ip_from" not in conf
    assert "real_ip_header" not in conf
