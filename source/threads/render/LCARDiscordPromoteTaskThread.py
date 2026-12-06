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

import time

from loguru import logger
import discord

from ...Settings import Settings

from ..LCATaskThread import LCATaskThread
from ...common.LCATextTemplate import LCATextTemplate
from ...models.LCAProjectFileModel import LCAProjectFileModel

class LCARDiscordPromoteTaskThread (LCATaskThread):

	def _run (self,
		project: LCAProjectFileModel,
	) -> None:

		class DiscordBot (discord.Client):
			async def on_ready (self) -> None:
				if len(self.guilds) != 1:
					logger.warning(f'Discord bot enabled on {len(self.guilds)} servers (needs exactly one)')
					return
				substitutions = project.get_text_template_substitutions('video')
				title = LCATextTemplate(
					Settings().series_from_id(project.series_id).video.discord_post_title,
					LCATextTemplate.VariableGroup.VIDEO,
				).substitute(substitutions)
				body = LCATextTemplate(
					Settings().series_from_id(project.series_id).video.discord_post_body,
					LCATextTemplate.VariableGroup.VIDEO,
				).substitute(substitutions)
				channel = discord.utils.get(
					self.guilds[0].channels,
					name = Settings().series_from_id(project.series_id).video.discord_channel_name.lstrip('#').lower(),
				)
				if title:
					await channel.create_thread( name = title, content = body )
				else:
					await channel.send( content = body )
				await self.close()

		intents = discord.Intents.default()
		intents.members = True
		while True:
			try:
				DiscordBot(intents = intents).run(Settings().integrations.discord.token)
				break
			except discord.errors.LoginFailure:
				logger.warning('Discord refused login, trying again in 5 seconds...')
				time.sleep(5)

