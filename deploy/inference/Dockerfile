FROM ubuntu:22.04
ARG LLAMA_RELEASE=b13083
ARG LLAMA_SHA256=2616602ba94944dd0e00bcf740cea3ab6547a2dcc60879168c27993e64caf78d
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 && rm -rf /var/lib/apt/lists/* \
 && curl --fail --location --silent --show-error "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-x64.tar.gz" -o /tmp/llama.tar.gz \
 && printf '%s  %s\n' "$LLAMA_SHA256" /tmp/llama.tar.gz | sha256sum -c - \
 && mkdir /opt/llama && tar -xzf /tmp/llama.tar.gz -C /opt/llama --strip-components=1 && rm /tmp/llama.tar.gz
USER 65534
ENTRYPOINT ["/opt/llama/llama-server"]
