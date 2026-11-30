FROM python:3.12-bookworm

WORKDIR /work/IATI-Stats

RUN python -m pip install "pip @ https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl#sha256=fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70"

COPY requirements.txt /work/IATI-Stats/requirements.txt

RUN git config --global --add safe.directory /work/IATI-Stats/data
RUN git config --global --add safe.directory /work/IATI-Stats/iati-data

RUN pip install -r /work/IATI-Stats/requirements.txt

COPY . /work/IATI-Stats
