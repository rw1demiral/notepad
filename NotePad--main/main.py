#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mini Notepad++ - Konsol Tabanlı Metin Editörü
"""

import curses
import os
import sys
import time

from editor import Editor
from file_manager import FileManager


COLOR_NORMAL = 1
COLOR_SELECTED = 2
COLOR_TOOLBOX = 3
COLOR_STATUS = 4
COLOR_SEARCH = 5
COLOR_HIGHLIGHT = 6
COLOR_LINENUM = 7
COLOR_CURSOR = 8
CURSOR_BLINK_INTERVAL = 0.5

class TextEditor:
    def __init__(self):
        self.editor = Editor()
        self.file_manager = None
        self.mode = "edit"
        self.search_query = ""
        self.replace_old = ""
        self.replace_new = ""
        self.input_buffer = ""
        self.input_prompt = ""
        self.scroll_row = 0
        self.scroll_col = 0
        self.cursor_blink_visible = True
        self.last_blink_toggle = time.monotonic()

    def init_colors(self):
        """Renkleri başlat"""
        curses.start_color()
        curses.use_default_colors()


        curses.init_pair(COLOR_NORMAL, curses.COLOR_WHITE, -1)
        curses.init_pair(COLOR_SELECTED, curses.COLOR_BLACK, curses.COLOR_YELLOW)
        curses.init_pair(COLOR_TOOLBOX, curses.COLOR_BLACK, curses.COLOR_WHITE)
        curses.init_pair(COLOR_STATUS, curses.COLOR_CYAN, -1)
        curses.init_pair(COLOR_SEARCH, curses.COLOR_BLACK, curses.COLOR_BLUE)
        curses.init_pair(COLOR_HIGHLIGHT, curses.COLOR_BLACK, curses.COLOR_RED)
        curses.init_pair(COLOR_LINENUM, curses.COLOR_GREEN, -1)
        curses.init_pair(COLOR_CURSOR, curses.COLOR_WHITE, -1)


        try:
            curses.curs_set(0)
        except:
            pass

    def reset_cursor_blink(self):
        """İmleci görünür hale getir ve blink zamanlayıcısını sıfırla"""
        self.cursor_blink_visible = True
        self.last_blink_toggle = time.monotonic()

    def update_cursor_blink(self):
        """Belirli aralıklarla imleç görünürlüğünü değiştir"""
        now = time.monotonic()
        if now - self.last_blink_toggle >= CURSOR_BLINK_INTERVAL:
            self.cursor_blink_visible = not self.cursor_blink_visible
            self.last_blink_toggle = now

    def get_ctrl_code(self, key):
        """Ctrl kombinasyonlarını hem int hem str olarak normalize et"""
        if isinstance(key, str) and len(key) == 1 and ord(key) < 32:
            return ord(key)
        if isinstance(key, int) and 0 <= key < 32:
            return key
        return None

    def is_enter_key(self, key):
        """Enter benzeri tuşları yakala"""
        if key in ("\n", "\r"):
            return True
        return key in (10, 13, getattr(curses, "KEY_ENTER", None))

    def is_backspace_key(self, key):
        """Backspace benzeri tuşları yakala"""
        if key in ("\b", "\x7f"):
            return True
        return key in (
            127,
            curses.KEY_BACKSPACE,
        )

    def is_printable_key(self, key):
        """Yazdırılabilir karakterleri tespit et"""
        return isinstance(key, str) and key.isprintable() and key not in ("\t",)

    def matches_special_key(self, key, *names):
        """curses sabitlerini güvenli şekilde karşılaştır"""
        if not isinstance(key, int):
            return False
        for name in names:
            if key == getattr(curses, name, None):
                return True
        return False

    def open_file_manager(self, mode):
        """Dosya yöneticisini aç"""
        self.file_manager = FileManager()
        self.file_manager.mode = mode
        self.mode = "file_manager"

    def move_cursor_to_line_boundary(self, to_end=False, select=False):
        """İmleci satır başına veya sonuna götür"""
        if select and self.editor.selection_start is None:
            self.editor.selection_start = (self.editor.cursor_row, self.editor.cursor_col)

        self.editor.cursor_col = len(self.editor.lines[self.editor.cursor_row]) if to_end else 0

        if select:
            self.editor.selection_end = (self.editor.cursor_row, self.editor.cursor_col)
            self.editor.selecting = False
        else:
            self.editor.clear_selection()

        self.reset_cursor_blink()

    def start_search_prompt(self, mode, initial_text=""):
        """Arama girdisi isteyen moda geç"""
        self.mode = mode
        self.input_buffer = initial_text

    def perform_search(self, stdscr, query, keep_navigation=False):
        """Arama yap ve sonucu uygun moda taşı"""
        if not query:
            self.editor.search_results = []
            self.show_message(stdscr, "Arama metni boş olamaz")
            return False

        count = self.editor.search(query)
        if count == 0:
            self.show_message(stdscr, "Eşleşme bulunamadı")
            return False

        self.editor.next_search_result()
        self.mode = "search_nav" if keep_navigation else "edit"
        return True

    def draw_toolbox(self, stdscr, width):
        """Üst şeridi çiz"""
        toolbox_items = [
            "Dosya İşlemleri:",
            "Aç(Ctrl+O)",
            "Kaydet(Ctrl+S)",
            "Farklı Kaydet(Ctrl+Shift+S)",
            "|",
            "Düzenle:",
            "Bul(Ctrl+F)",
            "Değiştir(Ctrl+H/Ctrl+R)",
            "Geri Al(Ctrl+Z)",
            "|",
            "Çıkış(ESC)"
        ]

        line = " ".join(toolbox_items)
        line = line[:width-1]


        stdscr.addstr(0, 0, line + " " * (width - len(line) - 1),
                     curses.color_pair(COLOR_TOOLBOX))

    def draw_status(self, stdscr, height, width):
        """Durum çubuğunu çiz"""
        if self.mode == "search":
            status = f" Ara: {self.input_buffer} | ESC: İptal | Enter: Ara"
        elif self.mode == "search_goto":
            status = f" Bul ve Gez: {self.input_buffer} | ESC: İptal | Enter: Ara"
        elif self.mode == "search_nav":
            status = f" Arama Gezinme: {self.editor.last_search} | Sol/Up: Önceki | Sağ/Down: Sonraki | Enter/ESC: Çık"
        elif self.mode == "replace_old":
            status = f" Değiştir - Eski: {self.input_buffer} | ESC: İptal"
        elif self.mode == "replace_new":
            status = f" Değiştir - Yeni: {self.input_buffer} | ESC: İptal | Enter: Değiştir"
        else:
            filename = self.editor.filename or "Yeni Dosya"
            modified = "*" if self.editor.modified else ""
            cursor_pos = f"Satır {self.editor.cursor_row + 1}, Sütun {self.editor.cursor_col + 1}"
            status = f" {filename}{modified} | {cursor_pos} | Arama: {len(self.editor.search_results)} sonuç"

        status = status[:width-1]
        stdscr.addstr(height - 1, 0, status, curses.color_pair(COLOR_STATUS))

    def is_in_selection(self, row, col):
        """Karakter seçim içinde mi kontrol et"""
        if self.editor.selection_start is None:
            return False

        start_row, start_col = self.editor.selection_start
        if self.editor.selecting:
            end_row, end_col = self.editor.cursor_row, self.editor.cursor_col
        else:
            end_row, end_col = self.editor.selection_end or (self.editor.cursor_row, self.editor.cursor_col)


        if (start_row, start_col) > (end_row, end_col):
            start_row, end_row = end_row, start_row
            start_col, end_col = end_col, start_col

        if row < start_row or row > end_row:
            return False
        if row == start_row and col < start_col:
            return False
        if row == end_row and col >= end_col:
            return False
        return True

    def is_in_search(self, row, col):
        """Karakter arama sonucu içinde mi"""
        for r, start, end in self.editor.search_results:
            if r == row and start <= col < end:
                return True
        return False

    def draw_editor(self, stdscr, height, width):
        """Editör alanını çiz"""
        editor_height = height - 3
        editor_width = width - 6


        if self.editor.cursor_row >= self.scroll_row + editor_height:
            self.scroll_row = self.editor.cursor_row - editor_height + 1
        if self.editor.cursor_row < self.scroll_row:
            self.scroll_row = self.editor.cursor_row

        if self.editor.cursor_col >= self.scroll_col + editor_width:
            self.scroll_col = self.editor.cursor_col - editor_width + 1
        if self.editor.cursor_col < self.scroll_col:
            self.scroll_col = max(0, self.editor.cursor_col - editor_width // 2)


        for i in range(editor_height):
            row_idx = self.scroll_row + i
            y = 1 + i

            if row_idx >= len(self.editor.lines):

                stdscr.addstr(y, 0, "~" + " " * (width - 2))
                continue

            line = self.editor.lines[row_idx]


            line_num = f"{row_idx + 1:4d} "
            stdscr.addstr(y, 0, line_num, curses.color_pair(COLOR_LINENUM))


            visible_line = line[self.scroll_col:self.scroll_col + editor_width]
            x = 6

            for j, char in enumerate(visible_line):
                col_idx = self.scroll_col + j


                if self.is_in_selection(row_idx, col_idx):
                    attr = curses.color_pair(COLOR_SELECTED)
                elif self.is_in_search(row_idx, col_idx):
                    attr = curses.color_pair(COLOR_SEARCH)
                else:
                    attr = curses.color_pair(COLOR_NORMAL)

                try:
                    stdscr.addstr(y, x + j, char, attr)
                except:

                    pass


            remaining = editor_width - len(visible_line)
            if remaining > 0:
                try:
                    stdscr.addstr(y, x + len(visible_line), " " * remaining)
                except:
                    pass


        cursor_y = 1 + (self.editor.cursor_row - self.scroll_row)
        cursor_x = 6 + (self.editor.cursor_col - self.scroll_col)

        if 1 <= cursor_y < height - 1 and 6 <= cursor_x < width and self.cursor_blink_visible:
            try:
                line = self.editor.lines[self.editor.cursor_row]
                stdscr.addstr(cursor_y, cursor_x, "|", curses.color_pair(COLOR_CURSOR) | curses.A_BOLD)
            except:
                pass

    def handle_edit_mode(self, stdscr, key):
        """Edit modu tuş işlemleri"""
        ctrl_code = self.get_ctrl_code(key)

        if key == curses.KEY_UP:
            self.editor.move_cursor(-1, 0)
        elif key == curses.KEY_DOWN:
            self.editor.move_cursor(1, 0)
        elif key == curses.KEY_LEFT:
            self.editor.move_cursor(0, -1)
        elif key == curses.KEY_RIGHT:
            self.editor.move_cursor(0, 1)
        elif self.matches_special_key(key, "CTL_LEFT"):
            self.editor.extend_selection(0, -1)
        elif self.matches_special_key(key, "CTL_RIGHT"):
            self.editor.extend_selection(0, 1)
        elif self.matches_special_key(key, "CTL_UP"):
            self.editor.extend_selection(-1, 0)
        elif self.matches_special_key(key, "CTL_DOWN"):
            self.editor.extend_selection(1, 0)
        elif self.matches_special_key(key, "KEY_SLEFT", "ALT_LEFT"):
            self.editor.extend_selection(0, -1, by_word=True)
        elif self.matches_special_key(key, "KEY_SRIGHT", "ALT_RIGHT"):
            self.editor.extend_selection(0, 1, by_word=True)
        elif self.matches_special_key(key, "KEY_SUP", "SHF_UP", "ALT_UP"):
            self.editor.extend_selection(-1, 0, by_word=True)
        elif self.matches_special_key(key, "SHF_DOWN", "ALT_DOWN"):
            self.editor.extend_selection(1, 0, by_word=True)
        elif key == curses.KEY_HOME:
            self.move_cursor_to_line_boundary(to_end=False)
        elif key == curses.KEY_END:
            self.move_cursor_to_line_boundary(to_end=True)
        elif self.matches_special_key(key, "KEY_SHOME"):
            self.move_cursor_to_line_boundary(to_end=False, select=True)
        elif self.matches_special_key(key, "KEY_SEND"):
            self.move_cursor_to_line_boundary(to_end=True, select=True)
        elif key == curses.KEY_PPAGE:
            self.editor.cursor_row = max(0, self.editor.cursor_row - 10)
            self.editor.cursor_col = min(self.editor.cursor_col, len(self.editor.lines[self.editor.cursor_row]))
            self.editor.clear_selection()
        elif key == curses.KEY_NPAGE:
            self.editor.cursor_row = min(len(self.editor.lines) - 1, self.editor.cursor_row + 10)
            self.editor.cursor_col = min(self.editor.cursor_col, len(self.editor.lines[self.editor.cursor_row]))
            self.editor.clear_selection()
        elif ctrl_code == 1:
            self.editor.select_all()
        elif ctrl_code == 6 or self.matches_special_key(key, "KEY_FIND", "KEY_SFIND"):
            self.start_search_prompt("search")
        elif ctrl_code == 7:
            self.start_search_prompt("search_goto", self.editor.last_search)
        elif ctrl_code == 18 or self.matches_special_key(key, "KEY_SREPLACE", "KEY_REPLACE", "ALT_H"):
            self.mode = "replace_old"
            self.input_buffer = ""
            self.input_prompt = "Eski: "
        elif ctrl_code == 15:
            self.open_file_manager("open")
        elif ctrl_code == 19 or self.matches_special_key(key, "KEY_SAVE"):
            if self.editor.filename:
                result = self.editor.save_file()
                if result is not True:
                    self.show_message(stdscr, f"Hata: {result}")
            else:
                self.open_file_manager("save")
        elif self.matches_special_key(key, "KEY_SSAVE"):
            self.open_file_manager("save")
        elif ctrl_code == 24:
            self.editor.cut()
        elif ctrl_code == 3:
            self.editor.copy()
        elif ctrl_code == 22:
            self.editor.paste()
        elif ctrl_code == 26 or self.matches_special_key(key, "KEY_UNDO", "KEY_SUNDO"):
            self.editor.undo()
        elif ctrl_code == 23 or self.matches_special_key(key, "CTL_BKSP"):
            self.editor.delete_word()
        elif self.is_enter_key(key):
            self.editor.new_line()
        elif self.is_backspace_key(key):
            self.editor.delete_char()
        elif key == curses.KEY_DC:
            self.editor.delete_forward()
        elif key == "\x1b" or key == 27:
            if self.editor.modified:
                return "confirm_exit"
            return "exit"
        elif self.is_printable_key(key):
            self.editor.insert_char(key)

        self.reset_cursor_blink()

        return None

    def handle_file_manager(self, stdscr, key):
        """Dosya yöneticisi tuş işlemleri"""
        if key in ("\x1b", 27):
            self.mode = "edit"
            self.file_manager = None
            self.reset_cursor_blink()
            return None

        if key == curses.KEY_UP:
            self.file_manager.navigate_up()
        elif key == curses.KEY_DOWN:
            self.file_manager.navigate_down()
        elif key == curses.KEY_LEFT:
            self.file_manager.go_parent()
        elif key == curses.KEY_RIGHT:
            path = self.file_manager.enter()
            if path:
                if self.file_manager.mode == "open":
                    result = self.editor.load_file(path)
                    if result is True:
                        self.mode = "edit"
                        self.file_manager = None
                        self.scroll_row = 0
                        self.scroll_col = 0
                    else:
                        self.file_manager.message = f"Hata: {result}"
                else:
                    self.file_manager.filename_input = os.path.basename(path)
        elif self.is_enter_key(key):
            if self.file_manager.mode == "save":
                path = self.file_manager.get_current_path()
                if path:
                    result = self.editor.save_file(path)
                    if result is True:
                        self.mode = "edit"
                        self.file_manager = None
                    else:
                        self.file_manager.message = f"Hata: {result}"
                else:
                    self.file_manager.message = "Dosya adı girin!"
            else:
                path = self.file_manager.enter()
                if path:
                    result = self.editor.load_file(path)
                    if result is True:
                        self.mode = "edit"
                        self.file_manager = None
                        self.scroll_row = 0
                        self.scroll_col = 0
                    else:
                        self.file_manager.message = f"Hata: {result}"
        elif self.is_backspace_key(key):
            if self.file_manager.mode == "save":
                self.file_manager.backspace()
        elif self.is_printable_key(key):
            if self.file_manager.mode == "save":
                self.file_manager.add_char(key)

        self.reset_cursor_blink()

        return None

    def handle_search_mode(self, stdscr, key):
        """Arama modu tuş işlemleri"""
        if key in ("\x1b", 27):
            self.mode = "edit"
            self.editor.search_results = []
        elif self.is_enter_key(key):
            self.perform_search(stdscr, self.input_buffer)
        elif self.is_backspace_key(key):
            self.input_buffer = self.input_buffer[:-1]
        elif self.is_printable_key(key):
            self.input_buffer += key

        self.reset_cursor_blink()

        return None

    def handle_search_goto_mode(self, stdscr, key):
        """Ctrl+G arama ve gezinme modu"""
        if key in ("\x1b", 27):
            self.mode = "edit"
        elif self.is_enter_key(key):
            self.perform_search(stdscr, self.input_buffer, keep_navigation=True)
        elif self.is_backspace_key(key):
            self.input_buffer = self.input_buffer[:-1]
        elif self.is_printable_key(key):
            self.input_buffer += key

        self.reset_cursor_blink()
        return None

    def handle_search_nav_mode(self, key):
        """Bulunan sonuçlar arasında gezin"""
        if key in ("\x1b", 27) or self.is_enter_key(key):
            self.mode = "edit"
        elif key in (curses.KEY_LEFT, curses.KEY_UP):
            self.editor.prev_search_result()
        elif key in (curses.KEY_RIGHT, curses.KEY_DOWN):
            self.editor.next_search_result()

        self.reset_cursor_blink()
        return None

    def handle_replace_mode(self, stdscr, key):
        """Değiştirme modu tuş işlemleri"""
        if key in ("\x1b", 27):
            self.mode = "edit"
        elif self.is_enter_key(key):
            if self.mode == "replace_old":
                self.replace_old = self.input_buffer
                self.input_buffer = ""
                self.mode = "replace_new"
            else:
                self.replace_new = self.input_buffer
                count = self.editor.replace_all(self.replace_old, self.replace_new)
                self.show_message(stdscr, f"{count} değişiklik yapıldı")
                self.mode = "edit"
        elif self.is_backspace_key(key):
            self.input_buffer = self.input_buffer[:-1]
        elif self.is_printable_key(key):
            self.input_buffer += key

        self.reset_cursor_blink()

        return None

    def show_message(self, stdscr, message):
        """Kısa süreli mesaj göster"""
        height, width = stdscr.getmaxyx()
        msg = message[:width-1]
        try:
            stdscr.addstr(height - 1, 0, msg, curses.color_pair(COLOR_HIGHLIGHT))
            stdscr.refresh()
            curses.napms(1500)
        except:
            pass

    def run(self, stdscr):
        """Ana döngü"""
        self.init_colors()
        stdscr.keypad(True)
        stdscr.timeout(100)

        while True:
            self.update_cursor_blink()
            height, width = stdscr.getmaxyx()


            stdscr.clear()

            if self.mode == "file_manager":
                self.file_manager.draw(stdscr, height, width)
            else:

                self.draw_toolbox(stdscr, width)


                self.draw_editor(stdscr, height, width)


                self.draw_status(stdscr, height, width)

            stdscr.refresh()


            try:
                key = stdscr.get_wch()
            except curses.error:
                continue


            if self.mode == "edit":
                result = self.handle_edit_mode(stdscr, key)
                if result == "exit":
                    break
                elif result == "confirm_exit":

                    self.show_message(stdscr, "Kaydetmek istiyor musunuz? (y/n)")
                    stdscr.refresh()
                    try:
                        confirm_key = stdscr.get_wch()
                    except curses.error:
                        continue

                    if confirm_key in ('y', 'Y', 'e', 'E'):
                        if self.editor.filename:
                            self.editor.save_file()
                        else:
                            self.open_file_manager("save")
                            continue
                    elif confirm_key in ('n', 'N', 'h', 'H'):
                        break
            elif self.mode == "file_manager":
                result = self.handle_file_manager(stdscr, key)
            elif self.mode == "search":
                result = self.handle_search_mode(stdscr, key)
            elif self.mode == "search_goto":
                result = self.handle_search_goto_mode(stdscr, key)
            elif self.mode == "search_nav":
                result = self.handle_search_nav_mode(key)
            elif self.mode in ("replace_old", "replace_new"):
                result = self.handle_replace_mode(stdscr, key)


def main():
    """Program giriş noktası"""
    editor = TextEditor()

    try:
        curses.wrapper(editor.run)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Hata: {e}")
        sys.exit(1)

    print("Mini Notepad++ kapatıldı.")


if __name__ == "__main__":
    main()
