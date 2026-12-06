# Reproducible environment: docker build -t bc-harvest-residue . && docker run -it -v "$PWD":/work bc-harvest-residue
FROM mambaorg/micromamba:1.5.10
COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml
RUN micromamba install -y -n base -f /tmp/environment.yml && micromamba clean -a -y
WORKDIR /work
