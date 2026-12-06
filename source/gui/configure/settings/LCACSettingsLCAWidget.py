"""
  " SPDX-License-Identifier: AGPL-3.0-or-later
  "
  " Litbrown Creator Assistant
  " Automation Software for Magic: the Gathering Online (TM) Content Creators
  " Copyright (C) 2026 Reid Litbrown
  "
  " This program is free software: you can redistribute it and/or modify
  " it under the terms of the GNU Affero General Public License as published
  " by the Free Software Foundation, either version 3 of the License, or
  " (at your option) any later version.
  "
  " This program is distributed in the hope that it will be useful,
  " but WITHOUT ANY WARRANTY; without even the implied warranty of
  " MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  " GNU Affero General Public License for more details.
  "
  " You should have received a copy of the GNU Affero General Public License
  " along with this program.  If not, see <https://www.gnu.org/licenses/>.
  "
  """

from loguru import logger

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from ....Assets import Assets
from ....Config import Config
from ....I18n import I18n
from ....Settings import Settings
from ....Util import Util

from ...LCAComboBox import LCAComboBox
from ...LCAFilePickerWidget import LCAFilePickerWidget
from ...LCALabel import LCALabel
from ...LCASeparator import LCASeparator
from ...LCAWidget import LCAWidget

class LCACSettingsLCAWidget (LCAWidget):
	
	def _setup_layout (self) -> None:
		layout = QVBoxLayout(self)
		if tabs := QTabWidget():
			for tab in ('general', 'schedule', 'multicast', 'thumbnail', 'render'):
				tabs.addTab( getattr(self, f'__build_{tab}_tab')(), I18n(self).tabs[tab].title )
		layout.addWidget(tabs)

	def __build_general_tab (self) -> QWidget:
		widget = QWidget()
		layout = QVBoxLayout(widget)
		layout.addWidget(LCALabel(I18n(self).tabs.general.project_location))
		if projectdir_location := LCAFilePickerWidget(
			Settings().tools.general.projects_location,
			LCAFilePickerWidget.Mode.Directory,
		):
			Settings().bind(projectdir_location, 'tools.general.projects_location')
		layout.addWidget(projectdir_location)
		layout.addWidget(LCASeparator.horizontal())
		layout.addWidget(LCALabel(I18n(self).tabs.general.www_location))
		if wwwdir_location := LCAFilePickerWidget(
			Settings().tools.general.www_directory,
			LCAFilePickerWidget.Mode.Directory,
		):
			Settings().bind(wwwdir_location, 'tools.general.www_directory')
		layout.addWidget(wwwdir_location)
		layout.addWidget(LCASeparator.horizontal())
		layout.addWidget(LCALabel(I18n(self).tabs.general.color_slider))
		if color_slider := QSlider(Qt.Orientation.Horizontal):
			color_slider.setMaximum(359)
			color_slider.setProperty('css_class', 'rainbow')
			Settings().bind(color_slider, 'tools.general.accent_hue')
		layout.addWidget(color_slider)
		layout.addWidget(LCASeparator.horizontal())
		layout.addWidget(LCALabel(I18n(self).tabs.general.time_display))
		if timedisplay_cbo := LCAComboBox():
			for text, val in (('9:23 AM', 'h:mm AP'), ('09:23', 'hh:mm')):
				timedisplay_cbo.addItem(text, val)
			timedisplay_cbo.setCurrentIndex(timedisplay_cbo.findData(Settings().tools.general.time_display_format))
			Settings().bind(timedisplay_cbo, 'tools.general.time_display_format')
		layout.addWidget(timedisplay_cbo)
		layout.addStretch()
		return widget

	def __build_schedule_tab (self) -> QWidget:
		widget = QWidget()
		layout = QVBoxLayout(widget)
		layout.addWidget(LCALabel(I18n(self).tabs.schedule.lbl_htmlrenderfile))
		if renderfile_location := QLineEdit():
			Settings().bind(renderfile_location, 'tools.schedule.render_file')
		layout.addWidget(renderfile_location)
		layout.addSpacing(layout.spacing())
		layout.addWidget(LCALabel(I18n(self).tabs.schedule.lbl_functocall))
		if functocall_line := QLineEdit(Settings().tools.schedule.render_function):
			functocall_line.setValidator(QRegularExpressionValidator(QRegularExpression('^[_$a-zA-Z][_$a-zA-Z0-9]*$')))
			Settings().bind(functocall_line, 'tools.schedule.render_function')
		layout.addWidget(functocall_line)
		layout.addSpacing(layout.spacing())
		layout.addWidget(LCALabel(I18n(self).tabs.schedule.lbl_outputfile))
		if outputfile_location := LCAFilePickerWidget(
			Settings().tools.schedule.output_file,
			LCAFilePickerWidget.Mode.SaveFile,
			'PNG Image Files (*.png)',
		):
			Settings().bind(outputfile_location, 'tools.schedule.output_file')
		layout.addWidget(outputfile_location)
		layout.addSpacing(layout.spacing())
		if tab_widget := QTabWidget():
			if discord_widget := QWidget():
				discord_layout = QVBoxLayout(discord_widget)
				discord_layout.addWidget(LCALabel(I18n(self).tabs.schedule.tabs.discord.publish))
				if discord_channel := QLineEdit():
					Settings().bind(discord_channel, 'tools.schedule.discord_channel_name')
				discord_layout.addWidget(discord_channel)
				discord_layout.addStretch()
			tab_widget.addTab(
				discord_widget,
				Assets.QIcon('external/icons/discord.png'),
				I18n(self).tabs.schedule.tabs.discord.tab_title,
			)
		layout.addWidget(tab_widget)
		layout.addStretch()
		return widget

	def __build_multicast_tab (self) -> QWidget:
		widget = QWidget()
		layout = QFormLayout(widget)
		layout.addWidget(LCALabel(f'<html><h3 style="text-align: center;">{I18n(self).tabs.multicast.hotkeys.title}</h3></html>'))
		for hotkey in ('startstop', 'mistake', 'mute', 'unmute', 'clip'):
			if key_edit := QKeySequenceEdit(QKeySequence(getattr(Settings().tools.multicast.hotkeys, hotkey))):
				key_edit.setClearButtonEnabled(True)
				key_edit.keySequenceChanged.connect( lambda l_seq, l_hotkey = hotkey, l_key_edit = key_edit : (
					self.__evt_multicast_hotkey_changed(l_hotkey, l_key_edit, l_seq)
				) )
				Settings().signals().changed.connect( lambda l_hotkey = hotkey, l_key_edit = key_edit : (
					self.__evt_settings_change_hotkey(l_hotkey, l_key_edit)
				) )
			layout.addRow( getattr(I18n(self).tabs.multicast.hotkeys, hotkey), key_edit )
		return widget

	def __evt_multicast_hotkey_changed (self, hk: str, key_edit: QKeySequenceEdit, seq: QKeySequence) -> None:
		str_seq = seq.toString().split(', ')[0]
		with QSignalBlocker(key_edit):
			key_edit.setKeySequence(QKeySequence(str_seq))
		if str_seq != getattr(Settings().tools.multicast.hotkeys, hk):
			with Settings():
				setattr(Settings().tools.multicast.hotkeys, hk, str_seq)

	def __evt_settings_change_hotkey (self, hotkey: str, key_edit: QKeySequenceEdit) -> None:
		new_seq = getattr(Settings().tools.multicast.hotkeys, hotkey)
		if new_seq != key_edit.keySequence().toString():
			with QSignalBlocker(key_edit):
				key_edit.setKeySequence(QKeySequence(new_seq))

	def __build_thumbnail_tab (self) -> QWidget:
		widget = QWidget()
		layout = QVBoxLayout(widget)
		layout.addWidget(LCALabel(I18n(self).tabs.thumbnail.render_file))
		if render_file_input := QLineEdit():
			Settings().bind(render_file_input, 'tools.thumbnail.render_file')
		layout.addWidget(render_file_input)
		layout.addSpacing(layout.spacing())
		layout.addWidget(LCALabel(I18n(self).tabs.thumbnail.render_func))
		if render_func_input := QLineEdit():
			Settings().bind(render_func_input, 'tools.thumbnail.render_func')
		layout.addWidget(render_func_input)
		layout.addStretch()
		return widget

	def __build_render_tab (self) -> QWidget:
		return LCALabel('render')

