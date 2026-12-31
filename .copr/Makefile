# COPR (método «make srpm») y también a mano:  make -f .copr/Makefile srpm outdir=/tmp/srpm
top := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
outdir ?= $(top)/dist

srpm:
	{ command -v rpmbuild && command -v spectool; } >/dev/null || dnf -y install rpm-build rpmdevtools
	rm -rf $(top)/.srpm && mkdir -p $(top)/.srpm $(outdir)
	cp $(top)/packaging/linux/* $(top)/packaging/rpm/*.patch $(top)/.srpm/
	spectool -g -C $(top)/.srpm $(top)/packaging/rpm/wii-gamepad.spec
	rpmbuild -bs --define "_sourcedir $(top)/.srpm" --define "_srcrpmdir $(outdir)" $(top)/packaging/rpm/wii-gamepad.spec
	rm -rf $(top)/.srpm
.PHONY: srpm
