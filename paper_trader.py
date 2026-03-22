"""Paper trading motoru - gerçek para kullanmadan simülasyon yapar."""


class PaperTrader:
    def __init__(self, initial_balance=10000.0):
        self.balance = initial_balance
        self.position = 0.0  # coin miktarı
        self.trades = []

    def buy(self, price, amount_usdt):
        """Belirtilen USDT miktarıyla alım yapar."""
        if amount_usdt > self.balance:
            amount_usdt = self.balance
        if amount_usdt <= 0:
            return None

        coin_amount = amount_usdt / price
        self.balance -= amount_usdt
        self.position += coin_amount

        trade = {
            "side": "buy",
            "price": price,
            "amount": coin_amount,
            "cost": amount_usdt,
            "balance": self.balance,
            "position": self.position,
        }
        self.trades.append(trade)
        return trade

    def sell(self, price, coin_amount=None):
        """Pozisyonun tamamını veya belirtilen miktarı satar."""
        if coin_amount is None:
            coin_amount = self.position
        if coin_amount <= 0 or coin_amount > self.position:
            return None

        revenue = coin_amount * price
        self.balance += revenue
        self.position -= coin_amount

        trade = {
            "side": "sell",
            "price": price,
            "amount": coin_amount,
            "cost": revenue,
            "balance": self.balance,
            "position": self.position,
        }
        self.trades.append(trade)
        return trade

    def portfolio_value(self, current_price):
        """Toplam portföy değerini hesaplar."""
        return self.balance + (self.position * current_price)

    def summary(self, current_price):
        """Portföy özeti döner."""
        total = self.portfolio_value(current_price)
        return {
            "balance_usdt": round(self.balance, 2),
            "position_coin": round(self.position, 8),
            "portfolio_value": round(total, 2),
            "total_trades": len(self.trades),
        }
