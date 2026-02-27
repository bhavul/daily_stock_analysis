# DingTalk Enterprise Bot Configuration

## DingTalk Bot
DingTalk bot message receiving requires the enterprise bot capability
https://open.dingtalk.com/document/dingstart/configure-the-robot-application

Message receiving has two modes: `HTTP Mode` (requires a public network address) and `Stream Mode`. `Stream Mode` is recommended.

Steps to create an application: https://open.dingtalk.com/document/dingstart/create-application

Application Development > Internal Enterprise Application > DingTalk Application > Create Application > Add Application Capability > Bot

### Add Bot

![img.png](add-dingding-bot.png)

### Configure Bot to Use Stream Mode

![configbot.png](configbot.png)

### Obtain Application Credentials
![img.png](appkey.png)

### Configure DingTalk Credentials
Configure the DingTalk application credentials in the configuration file
![img.png](envconfig.png)

### Publish Application
![img.png](img.png)

![img.png](group.png)

![img.png](add-group-bot.png)

### Scroll Down to See the Added Enterprise Bot
![img_1.png](img_1.png)

### Test Bot Commands
![img_3.png](img_3.png)
