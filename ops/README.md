# 운영 설정 예제

- [iperf3 systemd unit](examples/netdoctor-iperf3.service): SERVER-B에서 사용한 LAN 전용 서비스 구성 예제입니다.
- [설치·운영 가이드](../docs/operations/SERVER_OPERATION_GUIDE.md)
- [iperf3 구축 및 복구 기록](../docs/operations/IPERF3_SERVER_SETUP.md)

예제는 비특권 `iperf3` 계정, `192.168.0.3:5201` Bind, 합산 10 Mbps/1초 검사, 최대 시험 시간 10초를 사용합니다. 다른 환경에서는 실제 주소·계정·iperf3 지원 옵션·허용 Source를 확인한 뒤 적용합니다. 이 폴더를 Git으로 받는 것만으로 서비스가 설치되거나 변경되지는 않습니다.

실제 `/etc/systemd/system/` 설정, UFW·Caddy 인증 설정, `.env`와 인증정보는 이 폴더에 복사하지 않습니다.
