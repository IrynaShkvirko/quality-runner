export class OrdersPage {
  async check() { await expect(this.page).toHaveTitle('Orders'); }
}
