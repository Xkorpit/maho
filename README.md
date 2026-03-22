# Maho - Kripto Trading Bot

SMA (Simple Moving Average) kesişim stratejisi kullanan Python kripto alım-satım botu.

## Özellikler

- **Paper Trading**: Gerçek para kullanmadan sanal bakiye ile test
- **Live Trading**: Gerçek borsa bağlantısı ile alım-satım (Binance vb.)
- **SMA Stratejisi**: Golden Cross (AL) ve Death Cross (SAT) sinyalleri
- **Otomatik Döngü**: Belirlenen zaman aralığında sürekli kontrol

## Kurulum

```bash
pip install -r requirements.txt
```

## Yapılandırma

`.env.example` dosyasını `.env` olarak kopyalayın ve düzenleyin:

```bash
cp .env.example .env
```

| Değişken | Açıklama | Varsayılan |
|----------|----------|------------|
| `EXCHANGE_NAME` | Borsa adı (binance, bybit vb.) | `binance` |
| `API_KEY` | Borsa API anahtarı | - |
| `API_SECRET` | Borsa API gizli anahtarı | - |
| `SYMBOL` | İşlem çifti | `BTC/USDT` |
| `TIMEFRAME` | Mum zaman dilimi | `1h` |
| `TRADE_AMOUNT` | İşlem başına USDT miktarı | `100` |
| `MODE` | `paper` veya `live` | `paper` |

## Kullanım

### Paper Trading ile Test (Önerilen Başlangıç)

```bash
# Tek seferlik çalıştır - hızlı test için
python bot.py --once

# Sürekli çalıştır - her saat kontrol eder
python bot.py
```

### Testleri Çalıştır

```bash
python -m pytest tests/ -v
```

## Nasıl Çalışır?

1. Bot, borsadan mum (OHLCV) verilerini çeker
2. Kısa (10) ve uzun (30) periyot SMA hesaplar
3. **Golden Cross** (kısa SMA uzunu geçer) → AL sinyali
4. **Death Cross** (kısa SMA uzunun altına düşer) → SAT sinyali
5. Paper modda sanal bakiye ile, live modda gerçek işlem yapar

## Dosya Yapısı

```
maho/
├── bot.py              # Ana çalıştırma dosyası
├── config.py           # Ortam değişkenleri yapılandırması
├── exchange_client.py  # Borsa bağlantısı ve veri çekme
├── strategy.py         # SMA stratejisi ve sinyal üretimi
├── paper_trader.py     # Paper trading motoru
├── tests/
│   ├── test_strategy.py
│   └── test_paper_trader.py
├── requirements.txt
└── .env.example
```

## Uyarı

Bu bot eğitim amaçlıdır. Gerçek para ile kullanmadan önce paper trading modunda yeterince test edin. Kripto para yatırımları risk içerir.
