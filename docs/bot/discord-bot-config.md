# Discord Bot Configuration

## Discord Bot
Discord bot message receiving requires creating a bot application using the Discord Developer Portal
https://discord.com/developers/applications

Discord bot supports two message sending methods:
1. **Webhook Mode**: Simple configuration, low permissions, suitable for scenarios that only need to send messages
2. **Bot API Mode**: High permissions, supports receiving commands, requires configuring Bot Token and Channel ID

## Create Discord Bot

### 1. Log in to Discord Developer Portal
Visit https://discord.com/developers/applications and log in with your Discord account

### 2. Create Application
Click the "New Application" button, enter the application name (e.g., AI Stock Analysis Bot), then click "Create"

### 3. Configure Bot
Click "Bot" in the left navigation bar, then click the "Add Bot" button and confirm

### 4. Obtain Bot Token
On the Bot page, click the "Reset Token" button, then copy the generated Token (this is your `DISCORD_BOT_TOKEN`)

### 5. Configure Permissions
In the "Privileged Gateway Intents" section of the Bot page, enable the following options:
- Presence Intent
- Server Members Intent
- Message Content Intent

### 6. Add to Server
1. Click "OAuth2" > "URL Generator" in the left navigation bar
2. Under "Scopes", select:
   - `bot`
   - `applications.commands`
3. Under "Bot Permissions", select:
   - Send Messages
   - Embed Links
   - Attach Files
   - Read Message History
   - Use Slash Commands
4. Copy the generated URL, open it in a browser, and select the server to add the bot to

### 7. Obtain Channel ID
1. In the Discord client, enable Developer Mode: Settings > Advanced > Developer Mode
2. Right-click the channel where you want the bot to send messages, select "Copy ID" (this is your `DISCORD_MAIN_CHANNEL_ID`)

## Configure Environment Variables

Add the following configuration to your `.env` file:

```env
# Discord Bot Configuration
DISCORD_BOT_TOKEN=your-discord-bot-token
DISCORD_MAIN_CHANNEL_ID=your-channel-id
DISCORD_WEBHOOK_URL=your-webhook-url (optional)
DISCORD_BOT_STATUS=AI Stock Analysis | /help
```

## Webhook Mode Configuration (Optional)

If you only want to use Webhook mode to send messages without needing a Bot Token, follow these steps:

1. Right-click the channel, select "Edit Channel"
2. Click "Integrations" > "Webhooks" > "New Webhook"
3. Configure the Webhook name and avatar
4. Copy the Webhook URL (this is your `DISCORD_WEBHOOK_URL`)

## Supported Commands

Discord bot supports the following Slash commands:

1. `/analyze <stock_code> [full_report]` - Analyze the specified stock code
   - `stock_code`: Stock code, e.g., 600519
   - `full_report`: Optional, whether to generate a full report (including market overview)

2. `/market_review` - Get market review report

3. `/help` - View help information

## Test Bot

1. Make sure the bot has been successfully added to your server
2. Type `/help` in the channel, the bot will return help information
3. Type `/analyze 600519` to test stock analysis functionality
4. Type `/market_review` to test market review functionality

## Notes

1. Ensure your bot has sufficient permissions to send messages and use Slash commands in the channel
2. Regularly update your Bot Token to ensure security
3. Do not share your Bot Token with anyone
4. If the bot is not responding, check:
   - Whether the Bot Token is correct
   - Whether the Channel ID is correct
   - Whether the bot is online
   - Whether the bot has message sending permissions

## Troubleshooting

- **Bot not responding to commands**: Check if Bot Token and Channel ID are correct, ensure the bot has been added to the server
- **Slash commands not showing**: Wait some time (Discord needs to sync commands), or re-add the bot
- **Message sending failed**: Check channel permissions, ensure the bot has permission to send messages

## Related Links

- [Discord Developer Portal](https://discord.com/developers/applications)
- [Discord Bot Documentation](https://discordpy.readthedocs.io/en/stable/)
- [Discord Slash Commands](https://discord.com/developers/docs/interactions/application-commands)
