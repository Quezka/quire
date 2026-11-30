def test_drink_glass_logs_the_usual_glass(services):
    seen = services.water.drink_glass()
    assert seen.drunk == services.water.profile().glass_ml
    assert services.water.drink_glass().drunk == 2 * seen.drunk
