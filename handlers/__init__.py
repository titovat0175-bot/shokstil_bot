from handlers import admin, cart_handlers, catalog, checkout, common


def register_all(bot):
    common.register(bot)
    catalog.register(bot)
    cart_handlers.register(bot)
    checkout.register(bot)
    admin.register(bot)
