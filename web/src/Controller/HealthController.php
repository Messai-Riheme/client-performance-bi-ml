<?php

namespace App\Controller;

use App\Service\PredictionApiClient;
use Doctrine\DBAL\Connection;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\Routing\Attribute\Route;

/** Readiness probe used by the Docker health check. */
class HealthController extends AbstractController
{
    #[Route('/health', name: 'app_health', methods: ['GET'])]
    public function __invoke(Connection $connection, PredictionApiClient $api): JsonResponse
    {
        try {
            $connection->executeQuery('SELECT 1');
            $database = true;
        } catch (\Throwable) {
            $database = false;
        }
        $checks = ['database' => $database, 'prediction_api' => $api->isHealthy()];
        $ok = !in_array(false, $checks, true);

        return new JsonResponse(['status' => $ok ? 'ok' : 'degraded', 'checks' => $checks], $ok ? 200 : 503);
    }
}
