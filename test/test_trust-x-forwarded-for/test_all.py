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
def test_client_supplied_forwarded_for_is_appended_to(docker_compose, nginxproxy, forwarded_for):
    peer = peer_ip(nginxproxy)
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers", headers={'X-Forwarded-For': forwarded_for})
    assert r.status_code == 200
    assert header_value(r.text, 'X-Real-IP') == peer
    assert header_value(r.text, 'X-Forwarded-For') == f"{forwarded_for}, {peer}"


def test_forwarded_for_is_generated_without_one(docker_compose, nginxproxy):
    peer = peer_ip(nginxproxy)
    r = nginxproxy.get("http://web.nginx-proxy.tld/headers")
    assert header_value(r.text, 'X-Forwarded-For') == peer
