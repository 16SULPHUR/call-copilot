# Phone systems, and how we could listen in

_Checked on 2026-12-26, mostly in the companies' own documentation. Nothing below is decided or built yet._

## In short

- **We don't replace the phone system.** The company keeps its number, menu, queue and recording. We get a live copy of
  the sound.
- The copy can come from two places: **the phone system** or **the support person's browser**.
- The browser way is free, and needs no permission from a phone company. It fits as a first step.
- Our copilot doesn't care where words come from. A call only has to ring, be answered, be heard and end.

## What companies use

| Company | Typical phone system | Can it send us live sound? |
|---|---|---|
| Very small | A mobile phone | No. Only by moving to one of the systems below |
| Small and medium, India | Exotel, MyOperator, Tata Smartflo, Knowlarity, Ozonetel [1] | Exotel yes [2]. Smartflo's page describes voice bots only [3]. The others: not confirmed |
| Own phone box in the office | Yeastar and others | Yeastar yes, each person apart, only in its Ultimate plan [4] |
| Large, cloud | NiCE, Genesys, Five9, Amazon Connect. The first three had 55% of the worldwide cloud revenue in 2025 [5] | Genesys [6] and Amazon Connect [7] yes. The others: not checked |
| Large, own servers | Avaya, Genesys, Cisco [5] | Yes, over SIPREC, a standard for copying calls [8] |
| Builds its own | Twilio, Plivo | Yes, and you can choose whose sound you get [9] [10] |

## Four ways to get the sound

| Way | How | Good | Bad |
|---|---|---|---|
| **A. The browser** | The support person shares the tab they take calls in. That tab is the customer, the microphone is the support person | Free. Works with every phone system used in a browser. Two people, two sounds | One click per share. Only Chrome, Edge and similar [11]. Doesn't know who is calling |
| **B. The phone system sends a copy** | An admin adds one step to the call flow, with our address | Nothing to click. Tells us the caller's number | A connection per system. Costs money, needs business papers |
| **C. SIPREC** | The device at the edge of the company's phone network sends a copy | The standard for large companies | Google says up to several months per customer [8] |
| **D. We are the phone** | Our Phone page makes and takes real calls, through Exotel, Plivo or Twilio | One screen for all | The company has to move. Only for those without a system |

## What we need for each of them

```
 phone system or browser
        │  two sounds: customer, support person
        ▼
 one adapter per system ──▶ speech to text ──▶ calls.hear() ──▶ everything we already have
        │
        └── rings, answered, over ──▶ calls.ring(), answer(), end()
```

- **The right side exists.** The practice call, where Gemini plays the customer, already uses `calls.hear` like this.
- **Speech to text is new.** Until now the words came from recordings, or from the practice call itself.

**Gemini Transcribe Live 1** fits well [12]: it takes phone sound (8 kHz), knows Hindi and Indian English, and handles
people who switch between languages. It has a free tier. Paid, two sounds cost about 1.3 US cents per minute of call.
Limits: it can't tell people apart, so we need two separate sounds, and it has to reconnect every 10 minutes. On the free
tier Google may use the sound to improve its products, so only made-up calls there.

## Trying a real phone line

| | Free trial | Good for us? |
|---|---|---|
| Twilio | 75 minutes, 30 days, no card | **No.** The step that copies sound (`<Stream>`) is blocked during the trial [13] |
| Exotel | 7 or 15 days, its pages disagree [14] | Perhaps. Live sound has to be switched on for the account [2] |

For a full Exotel account, a sole owner needs a personal PAN, a shop, Udyam or trade certificate, and a GST number or proof
of exemption [15].

**One open question about Exotel.** Two of its pages say both people arrive mixed in one sound [2]. A newer page, marked
beta, says each piece is labelled with who it comes from [16]. Only a real call can settle it. Mixed sound would make the
forms worse, because their evidence depends on who said something.

## Suggested order

1. **The browser way**, tried with a call between two browser tabs or two people. Free.
2. **One adapter interface**, so that a phone system is a setting on the Connections page, like a help desk.
3. **Exotel** as the first real phone system, once there are business papers.
4. SIPREC and Genesys only if a large company asks.

## Before real customers

- Tell the caller at the start that the call is recorded and that software listens. India's data protection rules ask for
  a clear notice of the purpose [17]. We found nothing in them about live transcription in particular. Ask a lawyer.
- Use a paid key.
- Real calls in India have to go through a licensed phone company. Indian providers handle that part.
- Measure first how well Hinglish over a phone line is understood. We haven't done that.

## Sources

1. [Ozonetel's list of Indian providers](https://ozonetel.com/best-cloud-telephony-services) (a competitor's own list)
2. Exotel: [live sound](https://developer.exotel.com/docs/agentstream/stream-voicebot-applet), [types of streams](https://support.exotel.com/support/solutions/articles/3000108630)
3. [Tata Smartflo: live sound](https://docs.smartflo.tatatelebusiness.com/docs/bi-directional-audio-streaming-integration-document)
4. [Yeastar: live sound](https://help.yeastar.com/en/p-series-software-edition/administrator-guide/websocket-audio-streaming-overview.html)
5. [Metrigy: market shares](https://metrigy.com/product/ccaas-contact-center-platforms-quarterly-market-share-forecast-report-2025-4q25) (read as a search summary)
6. [Genesys: AudioHook Monitor](https://help.genesys.cloud/articles/audiohook-monitor-overview/)
7. [Amazon Connect: live sound](https://docs.aws.amazon.com/connect/latest/adminguide/customer-voice-streams.html)
8. [Google: SIPREC](https://docs.cloud.google.com/contact-center/insights/docs/siprec)
9. [Twilio: Media Streams](https://www.twilio.com/docs/voice/media-streams)
10. [Plivo: Audio Streams](https://www.plivo.com/docs/voice/api/audio-streams.md)
11. [Which browsers share the sound of a tab](https://caniuse.com/mdn-api_mediadevices_getdisplaymedia_audio_capture_support)
12. [Gemini Transcribe Live 1](https://aistudio.google.com/docs/models/gemini-transcribe-live-1)
13. [Twilio: voice during the trial](https://www.twilio.com/docs/usage/trials/try-out-voice)
14. Exotel: [trial](https://developer.exotel.com/docs/getting-started/trial-account), [questions about plans](https://developer.exotel.com/docs/faqs/pricing-plans)
15. [Exotel: papers for a sole owner](https://docs.exotel.com/business-phone-system/sole-proprietorship-or-individual)
16. [Exotel: newer page about live sound](https://developer.exotel.com/docs/agentstream/stream-voicebot-extension)
17. [EY: India's data protection rules](https://www.ey.com/content/dam/ey-unified-site/ey-com/en-in/pdf/2025/11/ey-india-dpdp-act-2023-and-rules-2025-pov.pdf) (read as a search summary)
