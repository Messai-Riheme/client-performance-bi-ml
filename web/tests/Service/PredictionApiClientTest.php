<?php

namespace App\Tests\Service;

use App\Service\PredictionApiClient;
use App\Service\PredictionApiException;
use PHPUnit\Framework\TestCase;
use Psr\Log\NullLogger;
use Symfony\Component\HttpClient\Exception\TransportException;
use Symfony\Component\HttpClient\MockHttpClient;
use Symfony\Component\HttpClient\Response\MockResponse;

final class PredictionApiClientTest extends TestCase
{
    private function client(callable|array|MockResponse $responses): PredictionApiClient
    {
        return new PredictionApiClient(new MockHttpClient($responses), new NullLogger(), 'http://api:5000/', 2.0);
    }

    public function testPredictSendsLegacyFieldNamesAndReturnsResult(): void
    {
        $body = ['prediction' => 1, 'label' => 'performant', 'probability' => 0.9, 'rule_prediction' => 1,
            'thresholds' => ['CA_TND' => 1.0, 'Recouvrement_€' => 1.0]];
        $captured = null;
        $api = $this->client(function (string $method, string $url, array $options) use ($body, &$captured) {
            $captured = [$method, $url, json_decode($options['body'], true)];

            return new MockResponse(json_encode($body), ['http_code' => 200]);
        });

        $result = $api->predict(85000.0, 20000.0);

        self::assertSame(1, $result['prediction']);
        self::assertSame('POST', $captured[0]);
        self::assertSame('http://api:5000/predict', $captured[1]);
        self::assertEquals(['CA_TND' => 85000, 'Recouvrement_€' => 20000], $captured[2]);
    }

    public function testValidationErrorFromApiIsForwarded(): void
    {
        $api = $this->client(new MockResponse(json_encode(['error' => 'Champ manquant : CA_TND.']), ['http_code' => 400]));

        $this->expectException(PredictionApiException::class);
        $this->expectExceptionMessage('Champ manquant');
        $api->predict(1.0, 1.0);
    }

    public function testUnreachableApiRaisesReadableError(): void
    {
        $api = $this->client(static fn () => throw new TransportException('connection refused'));

        $this->expectException(PredictionApiException::class);
        $this->expectExceptionMessage('indisponible');
        $api->predict(1.0, 1.0);
    }

    public function testUnexpectedPayloadIsRejected(): void
    {
        $api = $this->client(new MockResponse('{"foo": 1}', ['http_code' => 200]));

        $this->expectException(PredictionApiException::class);
        $api->predict(1.0, 1.0);
    }

    public function testHealth(): void
    {
        self::assertTrue($this->client(new MockResponse('{}', ['http_code' => 200]))->isHealthy());
        self::assertFalse($this->client(new MockResponse('{}', ['http_code' => 503]))->isHealthy());
    }
}
