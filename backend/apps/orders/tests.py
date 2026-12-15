from unittest.mock import patch
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase, APIClient
from apps.core.models import User
from apps.restaurants.models import Restaurant, MenuItem
from apps.payments.models import Transaction

class Flows(APITestCase):
    def setUp(self):
        call_command('initialize_catalog')
        call_command('initialize_catalog')
        self.assertEqual(Restaurant.objects.count(),4)
        self.assertEqual(MenuItem.objects.count(),15)
        self.item = MenuItem.objects.get(name='Margherita Pizza')
        self.shop = self.item.restaurant
        signup = dict(username='tester', email='tester@example.invalid', password='test-Only_314',
                      user_type='CUSTOMER',is_staff=True, is_superuser=True)
        r = self.client.post('/api/auth/register/',signup,format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertFalse(User.objects.get(username='tester').is_staff)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+r.data['access'])
        self.assertEqual(self.client.get('/api/core/users/me/').data['username'],'tester')
        self.owner = APIClient()
        self.owner.force_authenticate(user=self.shop.owner)
        self.assertEqual(self.owner.get('/api/core/addresses/').data['count'],0)
        address = self.client.post('/api/core/addresses/',dict(address_line_1='Demo Street',city='Demo',state='KA',postal_code='560001',is_default=True),format='json')
        self.assertEqual(address.status_code,201,address.data)
        self.address = address.data['id']
        self.assertEqual(self.owner.get('/api/core/addresses/').data['count'],0)
        line = self.client.post('/api/orders/cart-items/',dict(menu_item=self.item.id,quantity=1),format='json')
        self.assertEqual(line.status_code,201,line.data)
        self.assertEqual(self.client.get('/api/orders/cart-items/').data['count'],1)

    def checkout(self,method):
        r = self.client.post('/api/orders/orders/',dict(payment_method=method,address_id=self.address,
                             total_amount='0.01',promo_code='SAVE10'),format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(float(r.data['final_amount']),314.05)
        self.assertEqual(r.data['items'][0]['menu_item_name'],self.item.name)
        return r.data['id']

    def test_cod(self):
        order = self.checkout('COD')
        self.assertEqual(self.client.get('/api/orders/cart-items/').data['count'],0)
        self.assertEqual(self.owner.get(f'/api/orders/orders/?restaurant={self.shop.id}').data['count'],1)
        path = f'/api/orders/orders/{order}/'
        self.assertEqual(self.client.patch(path,{'status':'DELIVERED'}).status_code,403)
        for state in ['CONFIRMED','PREPARING','READY','OUT_FOR_DELIVERY','DELIVERED']:
            response = self.owner.patch(path,{'status':state})
            self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(self.client.get(f'/api/orders/order-status/?order={order}').data['count'],6)
        self.assertEqual(self.client.get(f'/api/orders/order-items/?order={order}').data['count'],1)
        review = dict(restaurant=self.shop.pk,order=order,rating=4,comment='Great meal!')
        r = self.client.post('/api/orders/reviews/',review,format='json')
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(self.client.post('/api/orders/reviews/',review,format='json').status_code,400)
        self.assertEqual(self.client.post(path+'reorder/').status_code,200)
        self.assertEqual(self.client.get('/api/orders/cart-items/').data['count'],1)

    @override_settings(RAZORPAY_ENABLED=True)
    @patch('apps.payments.views.gateway')
    def test_payment(self, gateway):
        pk = self.checkout('RAZORPAY')
        client = gateway.return_value
        client.order.create.return_value = {'id':'order_test'}
        path = '/api/payments/payments/'
        r = self.client.post(path+'create_razorpay_order/',{'order_id':pk,'amount':1})
        self.assertEqual(r.data['amount'],31405)
        payload = dict(razorpay_order_id='order_test',razorpay_payment_id='pay_test',razorpay_signature='signed')
        client.payment.fetch.return_value = dict(order_id='order_test',currency='INR',amount=1,status='captured',id='pay_test')
        self.assertEqual(self.client.post(path+'verify_payment/',payload).status_code,400)
        client.payment.fetch.return_value['amount'] = 31405
        for _ in range(2):
            self.assertEqual(self.client.post(path+'verify_payment/',payload).status_code,200)
        self.assertEqual(Transaction.objects.count(),1)
        self.assertEqual(self.client.get('/api/orders/cart-items/').data['count'],0)
