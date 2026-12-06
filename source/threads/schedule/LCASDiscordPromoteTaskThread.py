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
from ...integrations.LCAIntegrationErrors import *
from ...models.LCAProjectFileModel import LCAProjectFileModel

class LCASDiscordPromoteTaskThread (LCATaskThread):

	def _run (self,
		data: list[LCAProjectFileModel],
		schedule_title: str,
		schedule_desc: str,
	) -> None:
		
		class DiscordBot (discord.Client):
			async def on_ready (self) -> None:
				if len(self.guilds) != 1:
					logger.warning(f'Discord bot enabled on {len(self.guilds)} servers (needs exactly one)')
					return
				channel = discord.utils.get(
					self.guilds[0].channels,
					name = Settings().tools.schedule.discord_channel_name.lstrip('#').lower(),
				)
				attachment = discord.File(Settings().tools.schedule.output_file)
				if isinstance(channel, discord.TextChannel):
					await channel.send( content = schedule_desc, file = attachment )
				elif isinstance(channel, discord.ForumChannel):
					await channel.create_thread( name = schedule_title, content = body, file = attachment )
				else:
					raise LCAIntegrationUnexpectedError
				await self.close()

		intents = discord.Intents.default()
		intents.members = True
		try:
			DiscordBot(intents = intents).run(Settings().integrations.discord.token)
		except discord.errors.LoginFailure:
			raise LCAIntegrationBadCredentialsError

