from modules.contracts import ModuleDescriptor

MODULE = ModuleDescriptor(name='customer_orders', public_api='modules.customer_orders.api',
    owns=('customer_order', 'customer_order_item'), collaborates_with=('sales', 'engineering'),
    collaboration_apis=('modules.customer_orders.rebuilt_order_api',))
