# 常用任务。没有 make 也可以照抄下面的命令。

PY ?= python3
VERSION := $(shell cat VERSION)

.PHONY: help doctor test zip clean

help:
	@echo "make doctor  查看环境（字体、Pillow、PDF 支持）"
	@echo "make test    跑全部测试"
	@echo "make zip     打可上传的 Skill 包 novel-to-manga-$(VERSION).zip"
	@echo "make clean   清掉 __pycache__"

doctor:
	$(PY) scripts/ntm.py doctor

test:
	$(PY) -m unittest discover -s tests -v

# The platform requires one top-level folder inside the ZIP; git archive
# produces exactly that and leaves out .git, caches and projects/.
zip:
	git archive --format=zip --prefix=novel-to-manga/ \
		-o novel-to-manga-$(VERSION).zip HEAD
	@echo "built novel-to-manga-$(VERSION).zip"

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	find . -name '*.pyc' -delete
