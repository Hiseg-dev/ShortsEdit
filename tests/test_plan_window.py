import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import editor


class TestJanelaClipe(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(editor.ajustar_janela_clipe(0, 5, 10), (0.0, 5.0))
        self.assertEqual(editor.ajustar_janela_clipe(8, 10, 10), (8.0, 10.0))

    def test_borda_e_alem_da_duracao(self):
        # caso do erro real: inicio=10 num video de 10s -> ultimos 5s
        self.assertEqual(editor.ajustar_janela_clipe(10, 10, 10), (5.0, 10.0))
        self.assertEqual(editor.ajustar_janela_clipe(15, 20, 10), (5.0, 10.0))
        self.assertEqual(editor.ajustar_janela_clipe(-3, 2, 10), (0.0, 2.0))
        self.assertEqual(editor.ajustar_janela_clipe(0, 30, 10), (0.0, 10.0))

    def test_borda_com_duracao_quebrada(self):
        # video de 10.01s com cliente pedindo 10-10: nao pode sobrar 0.01s
        self.assertEqual(editor.ajustar_janela_clipe(10, 10, 10.01), (5.01, 10.01))
        start, end = editor.ajustar_janela_clipe(10, 22, 10.01)
        self.assertGreaterEqual(end - start, 5.0)

    def test_duracao_invalida(self):
        with self.assertRaises(ValueError):
            editor.ajustar_janela_clipe(0, 5, 0)
        with self.assertRaises(ValueError):
            editor.ajustar_janela_clipe(0, 5, 0.05)


if __name__ == "__main__":
    unittest.main()
