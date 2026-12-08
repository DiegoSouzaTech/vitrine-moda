def client_ip(request):
    # Confiável atrás do Railway; revise se mudar de hospedagem
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR')
