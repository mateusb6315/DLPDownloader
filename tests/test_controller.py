"""Falha e limpeza controladas no mediador da arquitetura raiz."""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt

from config.bootstrap import criar_aplicacao
from config.controller import ControladorDownload
from config.paths import caminho_icone
from config.preferences import Preferencias
from services._infra.arquivos import validar_destino
from services._models.download import Estado
from services._models.erros import Cancelado, ErroDependencia, ErroDownload
from services._models.progresso import EventoProgresso
from tests.apoio_vendor import criar_vendor
from ui.window import JanelaPrincipal


@pytest.mark.parametrize(
    "aceita,disponivel,fechou,avisou",
    [(True, True, True, False), (True, False, False, False), (False, True, False, True)],
)
def test_falha_de_integridade_oferece_reparo(
    qapp, qtbot, tmp_path, aceita, disponivel, fechou, avisou
):
    raiz = tmp_path / "app"
    vendor = criar_vendor(raiz)
    (vendor / "ffmpeg/avcodec.dll").write_bytes(b"adulterado")
    if disponivel:
        (vendor / "repair.exe").touch()
    janela, controlador = criar_aplicacao(
        qapp, raiz=raiz, dados=tmp_path / "dados", destino_padrao=tmp_path
    )
    qtbot.addWidget(janela)
    perguntas, avisos, erros = [], [], []

    def perguntar():
        perguntas.append(True)
        return aceita

    janela.perguntar_reparo = perguntar
    janela.avisar_reparo_manual = lambda: avisos.append(True)
    janela.exibir_erro = erros.append
    janela.show()
    controlador.inicializar()
    qtbot.waitUntil(lambda: bool(perguntas))
    if fechou:
        qtbot.waitUntil(lambda: not janela.isVisible())
    assert controlador.reparo_solicitado == fechou
    assert janela.isVisible() != fechou
    assert not janela.baixar.isEnabled()
    assert "Integridade inválida" in janela.status.text()
    assert bool(avisos) == avisou
    assert bool(erros) == (aceita and not disponivel)


@pytest.fixture
def preparar(qtbot, tmp_path):
    def montar(baixar, verificar=lambda cancelar: object()):
        janela = JanelaPrincipal(caminho_icone(), (("mp4", "Vídeo MP4", (), ""),))
        qtbot.addWidget(janela)
        preferencias = Preferencias(tmp_path / "dados/config.json", tmp_path)
        controlador = ControladorDownload(
            janela,
            carregar_preferencias=preferencias.carregar,
            salvar_preferencias=preferencias.salvar,
            validar_destino=validar_destino,
            verificar=verificar,
            criar_servico=lambda ferramentas: SimpleNamespace(baixar=baixar),
        )
        janela.show()
        controlador.inicializar()
        qtbot.waitUntil(janela.baixar.isEnabled)
        qtbot.keyClicks(janela.url, "https://example.com/video")
        return janela, controlador

    return montar


def test_escolha_da_pasta_persiste_e_considera_destino_anterior(preparar, qtbot, tmp_path):
    janela, _ = preparar(None)
    destino = tmp_path / "escolhido"
    destino.mkdir()
    iniciais = []

    def escolher(inicial):
        iniciais.append(Path(inicial))
        return str(destino) if len(iniciais) == 1 else ""

    janela.escolher_diretorio = escolher
    qtbot.mouseClick(janela.escolher, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(janela.escolher, Qt.MouseButton.LeftButton)
    assert iniciais == [tmp_path, destino]
    assert Preferencias(tmp_path / "dados/config.json", tmp_path).carregar() == (destino, "")
    assert Path(janela.destino.text()) == destino


def test_erro_apos_progresso_fecha_popup_e_retorna_ao_pronto(preparar, qtbot):
    def baixar(_pedido, _cancelar, progresso, _confirmar):
        progresso(EventoProgresso("baixando", "vídeo", 50, 100))
        progresso(EventoProgresso("finalizando"))
        raise ErroDownload("Falha na junção.")

    janela, controlador = preparar(baixar)
    erros, sucessos = [], []
    janela.exibir_erro = erros.append
    janela.exibir_sucesso = sucessos.append
    qtbot.mouseClick(janela.baixar, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: controlador.estado == Estado.PRONTO)
    assert controlador.thread is None
    assert janela.popup is None and janela.baixar.isEnabled()
    assert erros == ["Falha na junção."] and not sucessos


def test_fechar_durante_download_aguarda_cleanup_do_trabalhador(preparar, qtbot):
    iniciou = threading.Event()
    cancelou = threading.Event()
    liberar = threading.Event()

    def baixar(pedido, cancelar, _progresso, _confirmar):
        temporario = Path(pedido.destino) / "parcial"
        temporario.touch()
        iniciou.set()
        try:
            assert cancelar.wait(5)
            cancelou.set()
            assert liberar.wait(5)
            raise Cancelado()
        finally:
            temporario.unlink()

    janela, controlador = preparar(baixar)
    janela.perguntar_fechamento = lambda: True
    qtbot.mouseClick(janela.baixar, Qt.MouseButton.LeftButton)
    try:
        qtbot.waitUntil(iniciou.is_set)
        janela.close()
        qtbot.waitUntil(cancelou.is_set)
        assert janela.isVisible() and janela.popup is not None
        assert controlador.estado == Estado.CANCELANDO
    finally:
        liberar.set()
        qtbot.waitUntil(lambda: controlador.thread is None)
    qtbot.waitUntil(lambda: not janela.isVisible())
    assert janela.popup is None
    assert not list(Path(janela.destino.text()).iterdir())


def test_inicio_duplicado_e_cancelamento_preservam_interface_e_limpam_parcial(
    preparar, qtbot, tmp_path
):
    iniciou, cancelou, liberar = threading.Event(), threading.Event(), threading.Event()
    pedidos = []

    def baixar(pedido, cancelar, _progresso, _confirmar):
        pedidos.append(pedido)
        parcial = pedido.destino / "parcial"
        parcial.touch()
        iniciou.set()
        try:
            assert cancelar.wait(5)
            cancelou.set()
            assert liberar.wait(5)
            raise Cancelado()
        finally:
            parcial.unlink()

    janela, _ = preparar(baixar)
    sucessos, erros = [], []
    janela.exibir_sucesso = sucessos.append
    janela.exibir_erro = erros.append
    qtbot.mouseClick(janela.baixar, Qt.MouseButton.LeftButton)
    try:
        qtbot.waitUntil(iniciou.is_set)
        janela.download_solicitado.emit("https://example.com/segundo", "mp4", None, str(tmp_path))
        assert not janela.baixar.isEnabled()
        qtbot.mouseClick(janela.popup.cancelar, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(cancelou.is_set)
        assert not janela.baixar.isEnabled() and janela.popup is not None
    finally:
        liberar.set()
        qtbot.waitUntil(janela.baixar.isEnabled)
    assert [pedido.url for pedido in pedidos] == ["https://example.com/video"]
    assert not list(tmp_path.iterdir())
    assert janela.popup is None and not sucessos and not erros


@pytest.mark.parametrize("acao", ["baixar", "cancelar", "falhar", "fechar", "continuar"])
def test_pedido_durante_verificacao(preparar, qtbot, tmp_path, acao):
    liberar = threading.Event()
    verificacoes, pedidos = [], []

    def verificar(cancelar):
        verificacoes.append(cancelar)
        assert liberar.wait(5)
        if acao == "falhar":
            raise ErroDependencia("Integridade inválida")
        return object()

    def baixar(pedido, *_):
        pedidos.append(pedido)
        raise Cancelado()

    janela, controlador = preparar(baixar, verificar)
    try:
        qtbot.waitUntil(lambda: bool(verificacoes))
        assert janela.popup is None and janela.url.isEnabled()
        destino = tmp_path / "outra"
        destino.mkdir()
        janela.escolher_diretorio = lambda _: str(destino)
        janela.escolher.click()
        janela.baixar.click()
        popup = janela.popup
        etapas = []
        popup.finished.connect(lambda _: etapas.append(popup.etapa.text()))
        assert popup.etapa.text() == "Verificando ferramentas portáteis…"
        assert popup.barra.maximum() == 0 and not janela.baixar.isEnabled()
        janela.download_solicitado.emit("https://example.com/outro", "mp4", None, str(tmp_path))
        assert not pedidos and janela.popup is popup
        if acao == "cancelar":
            popup.cancelar.click()
            assert janela.popup is None and janela.baixar.isEnabled()
        elif acao in ("fechar", "continuar"):

            def confirmar():
                liberar.set()
                qtbot.waitUntil(lambda: controlador.thread is None)
                assert not pedidos
                return acao == "fechar"

            janela.perguntar_fechamento = confirmar
            janela.close()
    finally:
        liberar.set()
        qtbot.waitUntil(lambda: controlador.thread is None)
    assert len(verificacoes) == 1 and not verificacoes[0].is_set()
    assert janela.popup is None and Path(janela.destino.text()) == destino
    qtbot.waitUntil(lambda: janela.isVisible() == (acao != "fechar"))
    if acao in ("baixar", "continuar"):
        assert etapas == ["Preparando download…"]
        assert [(p.url, p.destino) for p in pedidos] == [("https://example.com/video", destino)]
    else:
        assert not pedidos
    if acao == "falhar":
        assert not janela.baixar.isEnabled() and janela.status.text() == "Integridade inválida"


def test_fechar_cancela_verificacao_apos_descartar_pedido(preparar, qtbot):
    iniciou = threading.Event()
    encerrou = threading.Event()

    def verificar(cancelar):
        iniciou.set()
        if cancelar.wait(5):
            encerrou.set()
        raise Cancelado()

    janela, controlador = preparar(None, verificar)
    qtbot.waitUntil(iniciou.is_set)
    janela.baixar.click()
    janela.popup.cancelar.click()
    janela.baixar.click()
    janela.perguntar_fechamento = lambda: True
    janela.close()
    qtbot.waitUntil(lambda: not janela.isVisible())
    assert encerrou.is_set() and controlador.thread is None and janela.popup is None
