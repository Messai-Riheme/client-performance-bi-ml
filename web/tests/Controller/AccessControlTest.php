<?php

namespace App\Tests\Controller;

use Symfony\Bundle\FrameworkBundle\Test\WebTestCase;

/** Pages that do not need a database: routing, templates and access rules. */
final class AccessControlTest extends WebTestCase
{
    public function testLoginPageIsPublic(): void
    {
        $client = static::createClient();
        $client->request('GET', '/');
        self::assertResponseIsSuccessful();
        self::assertSelectorTextContains('h3', 'Connexion');
    }

    public function testRegisterPageIsPublic(): void
    {
        $client = static::createClient();
        $client->request('GET', '/register');
        self::assertResponseIsSuccessful();
        self::assertSelectorExists('input[name="registration_form[username]"]');
    }

    /** @dataProvider protectedPages */
    public function testBusinessPagesRequireLogin(string $method, string $url): void
    {
        $client = static::createClient();
        $client->request($method, $url);
        self::assertResponseRedirects('/');
    }

    public static function protectedPages(): iterable
    {
        yield 'dashboard' => ['GET', '/dashboard'];
        yield 'prediction form' => ['GET', '/prediction'];
        yield 'prediction submit' => ['POST', '/predict'];
    }
}
